"""TranslationWorker 시험 (AC-04-2, AC-04-3, BR-U1-42 ~ 48). 스레드 없이 step 으로."""

from __future__ import annotations

import logging

import numpy as np
import pytest

from screen_translator.capture.source import Frame
from screen_translator.display.messages import DisplayQueue, StatusKind, StatusUpdate
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationJob, TranslationOutcome, Trigger
from screen_translator.pipeline.last_dialogue import LastDialogueHolder
from screen_translator.pipeline.server_gate import Action, ServerGate
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.translate_job import JobResult
from screen_translator.pipeline.worker import TranslationWorker
from screen_translator.translation.model_client import (
    ModelGenerationError,
    ModelHTTPError,
    ModelTimeout,
    ModelUnavailable,
)
from tests.fakes import FakeClock, FakeKeeper, FakeModelClient, ok_response, small_config

SIZE = (32, 18)
EMPTY = ok_response('{"speaker_source": "", "speaker_translation": "", "source": "", "translation": ""}')
BAD = ok_response("sorry")


class Rig:
    def __init__(self, *script, local: bool = True, prepared: bool = True):
        self.clock = FakeClock()
        self.client = FakeModelClient(script)
        self.slots = JobSlots()
        self.display = DisplayQueue()
        self.gate = ServerGate(local=local, clock=self.clock)
        if prepared:
            self.gate.prepared()
        self.reachable = True
        self.failed: list[int] = []
        self.keeper, self.last = FakeKeeper(), LastDialogueHolder()
        self.endpoints: list = []
        self.config = small_config(SIZE, local=local)
        self.worker = TranslationWorker(
            config=self.config, slots=self.slots, client=self.client, gate=self.gate, keeper=self.keeper,
            display=self.display, last=self.last, can_connect=lambda url: self.reachable,
            on_failed=self.failed.append, use_endpoint=self.endpoints.append, clock=self.clock,
        )  # fmt: skip
        self.count = 0

    def put(
        self, trigger: Trigger = Trigger.AUTO, dialogue_id: int | None = 7, partial: bool = False
    ) -> TranslationJob:
        self.count += 1
        frame = Frame(self.count, np.zeros((SIZE[1], SIZE[0], 3), np.uint8), self.clock())
        job = TranslationJob(self.count, trigger, frame, self.clock(), dialogue_id, partial)
        self.slots.put(job)
        return job

    def step(self, times: int = 1):
        for _ in range(times):
            self.worker.step(0)
        messages = self.display.drain()
        return [m for m in messages if isinstance(m, TranslationOutcome)], [
            (m.kind, m.active) for m in messages if isinstance(m, StatusUpdate)
        ]


def test_success_measures_from_start_and_uses_short_timeout():
    rig = Rig(ok_response())
    rig.put()
    rig.clock.advance(0.4)
    (outcome,), statuses = rig.step()
    assert outcome.kind is OutcomeKind.OK and outcome.result.translation == "네"
    assert outcome.elapsed_s == pytest.approx(0.4) and not outcome.waited_recovery
    assert statuses == [(StatusKind.TRANSLATING, True)]
    assert rig.client.calls[0][2] == 10 and rig.failed == []


@pytest.mark.parametrize("first", [BAD, ModelGenerationError("stopped")])
def test_format_and_generation_errors_retry_once(first, caplog):
    rig = Rig(first, ok_response())
    rig.put()
    (outcome,), _ = rig.step()
    assert outcome.kind is OutcomeKind.OK and outcome.retried
    assert len(caplog.records) >= 1  # 재요청으로 성공한 오류도 로그에 남김 (BR-U1-46)


def test_retry_is_shared_between_both_error_types(caplog):
    rig = Rig(BAD, ModelGenerationError("stopped"), ok_response())
    rig.put()
    (outcome,), _ = rig.step()
    assert (outcome.kind, outcome.error_kind) == (OutcomeKind.FAILED, ErrorKind.GENERATION)
    assert len(rig.client.calls) == 2 and rig.failed == [7]
    assert "sorry" in caplog.text  # 응답 원문
    assert rig.gate.next_action() is Action.TRANSLATE  # 서버는 정상


def test_failed_partial_translation_is_not_reported_as_a_failed_dialogue():
    rig = Rig(BAD, BAD)
    rig.put(Trigger.MANUAL, partial=True)
    (outcome,), _ = rig.step()
    assert outcome.kind is OutcomeKind.FAILED and rig.failed == []  # 다 나타나면 자동 번역이 따로 요청됨


def test_no_dialogue_is_not_an_error(caplog):
    caplog.set_level(logging.WARNING)
    rig = Rig(EMPTY)
    rig.put(Trigger.MANUAL)
    (outcome,), _ = rig.step()
    assert outcome.kind is OutcomeKind.EMPTY and not outcome.retried
    assert rig.failed == [] and not caplog.records


@pytest.mark.parametrize(
    "error, kind, detail",
    [
        (ModelUnavailable("x"), ErrorKind.UNAVAILABLE, ""),
        (ModelTimeout("x"), ErrorKind.TIMEOUT, "10"),
        (ModelHTTPError(404, "no model"), ErrorKind.HTTP, "404"),
    ],
)
def test_server_errors_do_not_retry_and_start_recovery(error, kind, detail):
    rig = Rig(error, ok_response(), ok_response())
    rig.put()
    (outcome,), _ = rig.step()
    assert (outcome.kind, outcome.error_kind, outcome.error_detail) == (OutcomeKind.FAILED, kind, detail)
    assert len(rig.client.calls) == 1 and rig.failed == [7]
    _, statuses = rig.step(2)  # 접속 확인 → 준비 요청
    assert statuses == [
        (StatusKind.PREPARING_MODEL, True), (StatusKind.PREPARING_MODEL, False), (StatusKind.SERVER_ERROR, False),
    ]  # fmt: skip
    assert rig.client.calls[1][2] == 300


def test_jobs_wait_while_server_is_down_and_run_after_recovery():
    rig = Rig(ModelUnavailable("x"), ok_response(), ok_response())
    rig.reachable = False
    rig.put()
    rig.step(2)
    rig.put(dialogue_id=8)
    rig.put(dialogue_id=9)
    outcomes, statuses = rig.step(3)
    assert outcomes == [] and statuses == []  # 확인하는 동안 "모델 준비 중" 이 깜빡이지 않음
    rig.reachable = True
    rig.clock.advance(5)
    (outcome,), _ = rig.step(3)  # 확인 → 준비 → 번역
    assert outcome.job.dialogue_id == 9 and outcome.kind is OutcomeKind.OK and outcome.waited_recovery


def test_hotkey_while_down_checks_immediately():
    rig = Rig(ModelUnavailable("x"), ok_response(), ok_response())
    rig.reachable = False
    rig.put()
    rig.step(2)
    rig.reachable = True
    rig.put(Trigger.MANUAL, dialogue_id=None)
    (outcome,), _ = rig.step(4)  # 깨어남 → 확인 → 준비 → 번역 (시계는 그대로)
    assert outcome.job.trigger is Trigger.MANUAL


def test_prepare_failure_shows_error_and_keeps_job():
    rig = Rig(ModelHTTPError(404, "no model"), ok_response(), ok_response(), prepared=False)
    rig.put()
    outcomes, statuses = rig.step()
    assert outcomes == [] and statuses[-1] == (StatusKind.SERVER_ERROR, True)
    rig.step()
    assert len(rig.client.calls) == 1  # 30초 전에는 다시 보내지 않음
    rig.clock.advance(31)
    (outcome,), _ = rig.step(3)
    assert outcome.kind is OutcomeKind.OK


def test_remote_server_retries_on_next_job_without_prepare():
    rig = Rig(ModelUnavailable("x"), ok_response(), local=False, prepared=False)
    rig.put()
    rig.step()
    rig.put()
    (outcome,), statuses = rig.step()
    assert outcome.kind is OutcomeKind.OK and statuses == [(StatusKind.TRANSLATING, True)]


def test_unexpected_error_fails_only_that_job():
    rig = Rig(RuntimeError("boom"), ok_response())
    rig.put()
    rig.put()
    rig.worker.step(0)
    rig.put()
    outcomes, _ = rig.step()
    assert [(o.kind, o.error_kind) for o in outcomes] == [
        (OutcomeKind.FAILED, ErrorKind.INTERNAL), (OutcomeKind.OK, None),
    ]  # fmt: skip


def test_nothing_is_shown_after_close():
    rig = Rig(lambda: None)
    job = rig.put()
    rig.slots.close()
    outcome = TranslationOutcome(job, OutcomeKind.FAILED, 0.0, error_kind=ErrorKind.UNAVAILABLE)
    rig.worker._finish(JobResult(outcome), rig.worker._setup)
    assert rig.display.drain() == [] and rig.failed == [] and rig.keeper.saved == []
