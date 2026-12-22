"""S1 TranslationPipeline: 캡처 · 번역 · 설정 감시 스레드의 시작과 정지 (PU1-R7, PU3-R7)."""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from screen_translator.config.reload import ConfigReloader
from screen_translator.pipeline.capture_stage import CaptureStage
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.worker import TranslationWorker

log = logging.getLogger(__name__)


class TranslationPipeline:
    def __init__(
        self,
        stage: CaptureStage,
        worker: TranslationWorker,
        slots: JobSlots,
        *,
        reloader: ConfigReloader | None = None,
        wake_capture: Callable[[], None],
        close_client: Callable[[], None],
    ) -> None:
        self._slots = slots
        self._wake_capture = wake_capture
        self._close_client = close_client
        self._stop = threading.Event()
        # 데몬: 끝나지 않는 스레드가 있어도 프로그램은 종료된다
        self._threads = [
            threading.Thread(target=stage.run, args=(self._stop,), name="capture", daemon=True),
            threading.Thread(target=worker.run, args=(self._stop,), name="translate", daemon=True),
        ]
        if reloader is not None:
            self._threads.append(
                threading.Thread(target=reloader.run, args=(self._stop,), name="reload", daemon=True)
            )

    def start(self) -> None:
        for thread in self._threads:
            thread.start()

    def signal_stop(self) -> None:
        """새 작업을 막고 모든 스레드에 멈추라고 알린다. 기다리지 않는다."""
        self._slots.close()
        self._stop.set()
        self._wake_capture()
        self._close_client()  # 진행 중인 모델 요청을 바로 끝냄

    def join(self, timeout_s: float) -> bool:
        """스레드가 모두 끝나면 True. timeout_s 는 모든 스레드를 합친 시간."""
        deadline = time.perf_counter() + timeout_s
        for thread in self._threads:
            thread.join(max(0.0, deadline - time.perf_counter()))
        left = [t.name for t in self._threads if t.is_alive()]
        if left:
            log.warning("시간 안에 끝나지 않은 스레드: %s", ", ".join(left))
        return not left
