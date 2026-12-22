"""번역 스레드가 하는 일: 모델 준비, 서버 복구, 작업 1건 번역 (흐름 4, BR-U1-42 ~ 48).

`step()` 은 스레드 없이 한 번씩 부를 수 있다 (PU1-T1).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from PIL import Image

from screen_translator.display.messages import DisplayQueue, StatusKind
from screen_translator.handlers.parsing import ParseError
from screen_translator.handlers.registry import HandlerRegistry
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationJob, TranslationOutcome
from screen_translator.pipeline.server_gate import Action, ServerGate
from screen_translator.pipeline.slots import JobSlots
from screen_translator.translation.model_client import (
    GenerationOptions,
    ModelClient,
    ModelGenerationError,
    ModelHTTPError,
    ModelTimeout,
    ModelUnavailable,
)

log = logging.getLogger(__name__)

IDLE_S = 0.5


class TranslationWorker:
    def __init__(
        self,
        *,
        slots: JobSlots,
        registry: HandlerRegistry,
        client: ModelClient,
        options: GenerationOptions,
        gate: ServerGate,
        display: DisplayQueue,
        can_connect: Callable[[], bool],
        on_failed: Callable[[int], None],
        base_size: tuple[int, int],
        timeout_s: float,
        prepare_timeout_s: float,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._slots = slots
        self._registry = registry
        self._client = client
        self._options = options
        self._gate = gate
        self._display = display
        self._can_connect = can_connect
        self._on_failed = on_failed
        self._base_size = base_size
        self._timeout_s = timeout_s
        self._prepare_timeout_s = prepare_timeout_s
        self._clock = clock

    def run(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.step(IDLE_S)
            except Exception:
                # 예상하지 못한 오류가 나도 스레드는 계속 돈다 (PU1-R5)
                log.exception("번역 스레드 오류", extra={"repeat_key": "worker"})
                stop.wait(IDLE_S)

    def step(self, timeout_s: float) -> None:
        action = self._gate.next_action()
        if action is Action.PREPARE:
            self._prepare()
        elif action is Action.CHECK:
            self._gate.checked(self._can_connect())
        elif action is Action.WAIT:
            if self._slots.wait_manual(min(timeout_s, self._gate.wait_s)):
                self._gate.hurry()
        else:
            job = self._slots.take(timeout_s)
            if job is not None:
                self._finish(self._translate(job))

    # ------------------------------------------------------------ 모델 준비

    def _prepare(self) -> None:
        """빈 이미지로 요청 1회를 보내 모델을 메모리에 올린다. 지시문 · 크기는 실제 번역과 같게 한다."""
        self._display.show_status(StatusKind.PREPARING_MODEL)
        start = self._clock()
        error: tuple[ErrorKind, str] | None = None
        try:
            handler = self._registry.get("dialogue")
            prepared = handler.crop(Image.new("RGB", self._base_size))
            self._client.chat(handler.build_messages(prepared), self._options, timeout_s=self._prepare_timeout_s)
        except ModelGenerationError:
            pass  # 생성 도중 중단이어도 모델은 올라와 있음
        except (ModelUnavailable, ModelTimeout, ModelHTTPError) as exc:
            error = self._server_error(exc, self._prepare_timeout_s)
            if not self._slots.closed:
                log.warning("모델 준비 실패 %s: %s", error[0].value, exc, extra={"repeat_key": f"prepare {error}"})
        finally:
            self._display.show_status(StatusKind.PREPARING_MODEL, False)
        if error is None:
            log.info("모델 준비됨 (%.1f초)", self._clock() - start)
            self._gate.prepared()
            self._display.show_status(StatusKind.SERVER_ERROR, False)
        else:
            self._gate.prepare_failed(connected=error[0] is not ErrorKind.UNAVAILABLE)
            self._display.show_status(StatusKind.SERVER_ERROR, error_kind=error[0], detail=error[1])

    @staticmethod
    def _server_error(exc: Exception, limit_s: float) -> tuple[ErrorKind, str]:
        if isinstance(exc, ModelTimeout):
            return ErrorKind.TIMEOUT, f"{limit_s:g}"
        if isinstance(exc, ModelHTTPError):
            return ErrorKind.HTTP, str(exc.status_code)
        return ErrorKind.UNAVAILABLE, ""

    # ------------------------------------------------------------ 작업 1건

    def _translate(self, job: TranslationJob) -> TranslationOutcome:
        self._display.show_status(StatusKind.TRANSLATING)
        waited = job.started_at < self._gate.ready_since
        retried = False

        def outcome(kind: OutcomeKind, **values) -> TranslationOutcome:
            elapsed = self._clock() - job.started_at
            return TranslationOutcome(job, kind, elapsed, retried=retried, waited_recovery=waited, **values)

        def record(kind: ErrorKind, exc: Exception, response: str | None, *, final: bool) -> None:
            if self._slots.closed:
                return  # 종료하느라 끊은 요청
            log.warning(
                "번역 오류 %s: %s | %s 작업 %d | 재요청 뒤 %s | 최종 실패 %s | 응답 %r",
                kind.value, exc, job.trigger.value, job.job_no,
                "예" if retried else "아니오", "예" if final else "아니오", response,
                extra={"repeat_key": f"server {kind.value}"} if kind.is_server else None,
            )  # fmt: skip

        try:
            handler = self._registry.get(job.screen_type)
            messages = handler.build_messages(handler.crop(Image.fromarray(job.frame.image)))
            while True:
                text: str | None = None
                try:
                    text = self._client.chat(messages, self._options, timeout_s=self._timeout_s).text
                    result = handler.parse(text, allow_empty=True)
                    return outcome(OutcomeKind.EMPTY if result.is_empty else OutcomeKind.OK, result=result)
                except (ParseError, ModelGenerationError) as exc:
                    # 형식 오류와 생성 중단은 합쳐서 1회만 다시 요청 (BR-U1-42)
                    kind = ErrorKind.FORMAT if isinstance(exc, ParseError) else ErrorKind.GENERATION
                    record(kind, exc, text, final=retried)
                    if retried:
                        return outcome(OutcomeKind.FAILED, error_kind=kind)
                    retried = True
        except (ModelUnavailable, ModelTimeout, ModelHTTPError) as exc:
            kind, detail = self._server_error(exc, self._timeout_s)
            record(kind, exc, None, final=True)
            return outcome(OutcomeKind.FAILED, error_kind=kind, error_detail=detail)
        except Exception as exc:
            log.exception("작업 %d 의 예상하지 못한 오류", job.job_no)
            return outcome(OutcomeKind.FAILED, error_kind=ErrorKind.INTERNAL, error_detail=type(exc).__name__)

    def _finish(self, outcome: TranslationOutcome) -> None:
        if self._slots.closed:
            return
        self._display.show_outcome(outcome)
        job = outcome.job
        log.info(
            "%s 작업 %d %s %.2f초%s", job.trigger.value, job.job_no, outcome.kind.value, outcome.elapsed_s,
            " (서버 복구를 기다림)" if outcome.waited_recovery else "",
        )  # fmt: skip
        if outcome.kind is OutcomeKind.FAILED:
            if job.dialogue_id is not None and not job.partial:  # 일부 번역의 실패는 최종 번역과 무관
                self._on_failed(job.dialogue_id)
            if outcome.error_kind is not None and outcome.error_kind.is_server:
                self._gate.server_failed()
