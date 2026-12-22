"""캡처 스레드가 하는 일: 새 화면 판정 → 자동 번역 요청, 수동 번역 요청 (흐름 2 · 3).

`step()` 은 스레드 없이 한 번씩 부를 수 있다 (PU1-T1). 재생 시험은 `process_frame()` 을 그대로 쓴다 (PU1-T3). 녹화 도구는 `observers` 로 화면과 단축키를 함께 받는다.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from itertools import count
from typing import Callable, Protocol

from screen_translator.capture.source import Frame, FrameSource
from screen_translator.config.models import DialogueScreenSpec
from screen_translator.pipeline.jobs import TranslationJob, Trigger
from screen_translator.pipeline.slots import JobSlots
from screen_translator.recognition.change_detector import ChangeDetector, ChangeState
from screen_translator.recognition.classifier import DIALOGUE, ScreenClassifier
from screen_translator.recognition.evidence import ScreenEvidenceReader

log = logging.getLogger(__name__)

WAIT_S = 0.1


class CaptureObserver(Protocol):
    def on_frame(self, frame: Frame) -> None: ...

    def on_hotkey(self, pressed_at: float) -> None: ...


class CaptureStage:
    def __init__(
        self,
        source: FrameSource,
        slots: JobSlots,
        *,
        auto: DialogueScreenSpec | None = None,
        observers: tuple[CaptureObserver, ...] = (),
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """auto: 자동 번역의 판정 값. None 이면 자동 번역을 끈다 (대사 번호도 없음)."""
        self._source = source
        self._slots = slots
        self._observers = observers
        self._clock = clock
        self._requests: queue.SimpleQueue[float] = queue.SimpleQueue()
        self._failures: queue.SimpleQueue[int] = queue.SimpleQueue()
        self._reader = ScreenEvidenceReader(auto) if auto else None
        self._detector = ChangeDetector(auto) if auto else None
        self._classifier = ScreenClassifier()
        self._job_numbers = count(1)
        self._last_no = 0

    # ---------------------------------------------------- 다른 스레드에서 부름

    def request_manual(self, pressed_at: float) -> None:
        self._requests.put(pressed_at)
        self._source.wake()

    def notify_failed(self, dialogue_id: int) -> None:
        """번역에 실패한 대사. 사라졌다가 다시 나타나면 한 번 더 요청한다 (BR-U1-21)."""
        self._failures.put(dialogue_id)

    # ------------------------------------------------------------ 캡처 스레드

    def run(self, stop: threading.Event) -> None:
        try:
            while not stop.is_set():
                try:
                    self.step(WAIT_S)
                except Exception:
                    log.exception("캡처 스레드 오류", extra={"repeat_key": "capture"})
                    stop.wait(WAIT_S)
        finally:
            self._source.stop()

    def step(self, timeout_s: float) -> None:
        self._source.tick()
        frame = self._source.wait_new(self._last_no, timeout_s)
        if frame is not None:
            self._new_frame(frame)
        while True:
            try:
                pressed_at = self._requests.get_nowait()
            except queue.Empty:
                return
            self._translate_now(pressed_at)

    def process_frame(self, frame: Frame) -> None:
        """새 화면 1장을 처리한다. 같은 화면이 두 번 오지 않는다 (PU1-P2)."""
        for observer in self._observers:
            observer.on_frame(frame)
        if self._detector is None or self._reader is None:
            return
        self._apply_failures()
        evidence = self._reader.read(frame.image)
        is_dialogue = self._classifier.classify(evidence) == DIALOGUE
        if self._detector.update(evidence, frame.captured_at, is_dialogue=is_dialogue) is ChangeState.STABLE:
            dialogue = self._detector.current()
            assert dialogue is not None and dialogue.completed_at is not None
            self._put(
                TranslationJob(
                    next(self._job_numbers), Trigger.AUTO, frame, dialogue.completed_at, dialogue.dialogue_id
                )
            )

    def reset_detection(self) -> None:
        """캡처를 새로 시작함 (게임 창을 다시 찾음, 끊김). 마지막 대사는 기억한다 (BR-U1-62)."""
        if self._detector is not None:
            self._detector.reset()

    def _new_frame(self, frame: Frame) -> None:
        self._last_no = frame.no
        self.process_frame(frame)

    def _apply_failures(self) -> None:
        while self._detector is not None:
            try:
                self._detector.mark_failed(self._failures.get_nowait())
            except queue.Empty:
                return

    def _put(self, job: TranslationJob) -> None:
        for dropped in self._slots.put(job):
            # 밀려난 대사가 마지막 대사면 다시 나타날 때 요청한다 (BR-U1-21)
            if self._detector is None or dropped.partial or dropped.dialogue_id in (None, job.dialogue_id):
                continue
            self._detector.mark_failed(dropped.dialogue_id)

    def _translate_now(self, pressed_at: float) -> None:
        for observer in self._observers:
            observer.on_hotkey(pressed_at)
        frame = self._source.latest()
        if frame is None:
            log.info("게임 화면이 없어 단축키를 무시함")  # 상태 줄에 이유가 이미 보임 (BR-U1-63)
            return
        if frame.no != self._last_no:
            self._new_frame(frame)  # 번역할 화면과 판정한 화면을 같게 한다
        self._apply_failures()
        dialogue = self._detector.mark_handled() if self._detector is not None else None
        self._put(
            TranslationJob(
                next(self._job_numbers),
                Trigger.MANUAL,
                frame,
                pressed_at,
                dialogue_id=dialogue.dialogue_id if dialogue else None,
                partial=dialogue is not None and not dialogue.complete,
            )
        )
