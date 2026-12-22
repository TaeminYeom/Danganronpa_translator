"""번역 스레드가 하는 일: 모델 준비, 서버 복구, 설정 바꾸기, 번역 → 표시 → 저장 (흐름 4, U3 흐름 2).

`step()` 은 스레드 없이 한 번씩 부를 수 있다 (PU1-T1). 번역 1건의 내용은 `translate_job.py` 가 맡는다.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import replace
from datetime import datetime
from typing import Callable

from screen_translator.config.runtime import RuntimeConfig
from screen_translator.display.messages import DisplayQueue, StatusKind
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationJob, TranslationOutcome, Trigger
from screen_translator.pipeline.last_dialogue import LastDialogueHolder
from screen_translator.pipeline.server_gate import Action, ServerGate
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.translate_job import JobResult, JobTranslator, RequestSetup, server_error
from screen_translator.storage.records import AUTO, IMPROVE, MANUAL, OK, LogRecord, SaveRequest
from screen_translator.storage.text_files import RecordKeeper
from screen_translator.translation.context import ContextMemory
from screen_translator.translation.model_client import (
    EndpointConfig,
    ModelClient,
    ModelGenerationError,
    ModelHTTPError,
    ModelTimeout,
    ModelUnavailable,
)

log = logging.getLogger(__name__)

IDLE_S = 0.5
_TRIGGERS = {Trigger.AUTO: AUTO, Trigger.MANUAL: MANUAL, Trigger.IMPROVE: IMPROVE}


class TranslationWorker:
    def __init__(
        self,
        *,
        config: RuntimeConfig,
        slots: JobSlots,
        client: ModelClient,
        keeper: RecordKeeper,
        display: DisplayQueue,
        last: LastDialogueHolder,
        can_connect: Callable[[str], bool],
        on_failed: Callable[[int], None],
        use_endpoint: Callable[[EndpointConfig], None] = lambda endpoint: None,
        gate: ServerGate | None = None,
        clock: Callable[[], float] = time.perf_counter,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        """use_endpoint: 서버 · 모델이 바뀌면 부름 (client 의 연결을 바꾸는 함수)."""
        self._slots = slots
        self._client = client
        self._keeper = keeper
        self._display = display
        self._last = last
        self._can_connect = can_connect
        self._on_failed = on_failed
        self._use_endpoint = use_endpoint
        self._gate = gate or ServerGate(local=config.local, clock=clock)
        self._clock = clock
        self._now = now
        self._context = ContextMemory(config.settings.context.lines)
        self._setup = RequestSetup(config)
        self._translator = JobTranslator(
            client, keeper.store, self._context,
            on_request=lambda: display.show_status(StatusKind.TRANSLATING), is_closed=lambda: slots.closed, now=now,
        )  # fmt: skip
        self._next_config: RuntimeConfig | None = None
        self._config_lock = threading.Lock()
        self._saved = True

    def configure(self, config: RuntimeConfig) -> None:
        """다른 스레드에서 부름. 진행 중인 작업이 끝난 뒤 적용한다 (BR-U3-74). 연달아 부르면 마지막 것만 쓴다."""
        with self._config_lock:
            self._next_config = config
        self._slots.wake()

    def run(self, stop: threading.Event) -> None:
        try:
            while not stop.is_set():
                try:
                    self.step(IDLE_S)
                except Exception:
                    # 예상하지 못한 오류가 나도 스레드는 계속 돈다 (PU1-R5)
                    log.exception("번역 스레드 오류", extra={"repeat_key": "worker"})
                    stop.wait(IDLE_S)
        finally:
            self._keeper.close()  # 시작한 저장은 이미 끝났다 (PU3-R7)

    def step(self, timeout_s: float) -> None:
        self._apply_config()
        action = self._gate.next_action()
        if action is Action.PREPARE:
            self._prepare()
        elif action is Action.CHECK:
            self._gate.checked(self._can_connect(self._setup.config.settings.server.base_url))
        elif action is Action.WAIT:
            if self._slots.wait_manual(min(timeout_s, self._gate.wait_s)):
                self._gate.hurry()
        else:
            job = self._slots.take(timeout_s)
            if job is not None:
                self._work(job)

    # ------------------------------------------------------------ 설정 바꾸기

    def _apply_config(self) -> None:
        with self._config_lock:
            new, self._next_config = self._next_config, None
        if new is None:
            return
        old, old_setup = self._setup.config, self._setup
        self._setup = RequestSetup(new)
        self._context.set_size(new.settings.context.lines)
        if new.endpoint != old.endpoint:
            self._use_endpoint(new.endpoint)
        if new.local and not old.local:
            self._display.update_options(external_server=False, base_url=new.settings.server.base_url)
        if (new.endpoint.base_url, new.endpoint.model) != (old.endpoint.base_url, old.endpoint.model):
            self._gate.reset(local=new.local)
            self._display.show_status(StatusKind.SERVER_ERROR, False)
        elif new.glossary is not old.glossary or self._setup.request_id != old_setup.request_id:
            # 앞부분이 바뀌면 첫 번역이 느려진다. 기다리는 작업이 없을 때만 미리 읽게 한다 (PU3-P4)
            if new.local and not self._slots.waiting:
                self._gate.warm_up()
        if new.glossary is not old.glossary:
            self._show_storage(self._keeper.refresh_candidates(new.profile_id, new.glossary))

    # ------------------------------------------------------------ 모델 준비

    def _prepare(self) -> None:
        """빈 이미지로 요청 1회를 보내 모델을 메모리에 올린다. 요청 글 · 크기는 실제 번역과 같게 한다."""
        self._display.show_status(StatusKind.PREPARING_MODEL)
        limit_s = self._setup.config.settings.server.prepare_timeout_s
        start = self._clock()
        error: tuple[ErrorKind, str] | None = None
        try:
            self._client.chat(self._setup.warm_up_messages(), self._setup.config.options, timeout_s=limit_s)
        except ModelGenerationError:
            pass  # 생성 도중 중단이어도 모델은 올라와 있음
        except (ModelUnavailable, ModelTimeout, ModelHTTPError) as exc:
            error = server_error(exc, limit_s)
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

    # ------------------------------------------------------------ 작업 1건

    def _work(self, job: TranslationJob) -> None:
        if job.trigger is Trigger.IMPROVE:
            job = self._latest_target(job)
        setup = self._setup
        waited = job.started_at < self._gate.ready_since
        done = self._translator.translate(job, setup)
        elapsed = self._clock() - job.started_at
        self._finish(replace(done, outcome=replace(done.outcome, elapsed_s=elapsed, waited_recovery=waited)), setup)

    def _latest_target(self, job: TranslationJob) -> TranslationJob:
        """기다리는 사이 같은 줄이 다시 번역됐으면 그 결과에서 이어 간다."""
        now = self._last.current
        same = now is not None and job.target is not None and now.line_id == job.target.line_id
        return replace(job, target=now) if same else job

    def _finish(self, done: JobResult, setup: RequestSetup) -> None:
        """표시를 먼저 요청하고 저장한다 (PU3-P2)."""
        if self._slots.closed:
            return
        outcome, job = done.outcome, done.outcome.job
        finished_at = self._now()
        self._remember(done)  # 표시된 뒤 바로 누른 Shift+F9 도 이 대사를 가리키게 표시보다 먼저 한다
        self._display.show_outcome(outcome)
        log.info(
            "%s 작업 %d %s %.2f초%s%s", job.trigger.value, job.job_no, outcome.kind.value, outcome.elapsed_s,
            " (캐시)" if outcome.from_cache else "", " (서버 복구를 기다림)" if outcome.waited_recovery else "",
        )  # fmt: skip
        if outcome.kind is OutcomeKind.FAILED:
            # 일부 번역의 실패는 최종 번역과 무관하고, 수동 재번역의 실패는 이전 번역이 남아 있다
            if job.dialogue_id is not None and not job.partial and job.trigger is not Trigger.IMPROVE:
                self._on_failed(job.dialogue_id)
        if outcome.server_failed or (outcome.error_kind is not None and outcome.error_kind.is_server):
            self._gate.server_failed()
        if outcome.kind is not OutcomeKind.EMPTY:
            request = SaveRequest(self._record(outcome, finished_at, setup.config), done.cache, outcome.candidates)
            self._show_storage(self._keeper.save(request, setup.config.glossary))

    def _remember(self, done: JobResult) -> None:
        """번역 창의 가장 최근 대사를 수동 재번역의 대상으로 둔다."""
        outcome, now = done.outcome, self._last.current
        if done.last is not None:
            # 재번역하는 사이에 새 대사가 나왔으면 그 대사가 최근 것이다
            if outcome.job.trigger is not Trigger.IMPROVE or (now is not None and now.line_id == done.last.line_id):
                self._last.current = done.last
        elif outcome.kind is OutcomeKind.FAILED and outcome.job.trigger is not Trigger.IMPROVE and now is not None:
            # 같은 대사를 다시 번역하다 실패하면 창에 이전 번역이 남는다 (BR-U1-52)
            if outcome.job.dialogue_id is None or outcome.job.dialogue_id != now.dialogue_id:
                self._last.current = None

    def _record(self, outcome: TranslationOutcome, finished_at: datetime, config: RuntimeConfig) -> LogRecord:
        result, job = outcome.result, outcome.job
        failed = outcome.kind is OutcomeKind.FAILED
        return LogRecord(
            finished_at=finished_at,
            profile=config.profile_id,
            screen_type=outcome.screen_type,
            trigger=_TRIGGERS[job.trigger],
            status=(outcome.error_kind or ErrorKind.INTERNAL).value if failed else OK,
            elapsed_s=outcome.elapsed_s,
            model=config.settings.server.model,
            external=not config.local,
            speaker_source=result.speaker_source if result else "",
            speaker=result.speaker_translation if result else "",
            source=result.source if result else "",
            translation=result.translation if result else "",
            from_cache=outcome.from_cache,
            partial=job.partial,
            waited_recovery=outcome.waited_recovery,
            retry_count=outcome.retry_count,
            review_reasons=outcome.reasons,
            mismatches=outcome.mismatches,
        )

    def _show_storage(self, saved: bool) -> None:
        if saved != self._saved:
            self._saved = saved
            self._display.show_status(StatusKind.STORAGE_ERROR, not saved)
