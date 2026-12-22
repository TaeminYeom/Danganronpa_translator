"""JobSlots 시험 (BR-U1-30 ~ 33)."""

from __future__ import annotations

import threading
import time

from screen_translator.capture.source import Frame
from screen_translator.pipeline.jobs import TranslationJob, Trigger
from screen_translator.pipeline.slots import JobSlots


def job(no: int, trigger: Trigger, at: float | None = None) -> TranslationJob:
    at = float(no) if at is None else at
    return TranslationJob(no, trigger, Frame(no, None, at), at)


def auto(no, at=None):
    return job(no, Trigger.AUTO, at)


def manual(no, at=None):
    return job(no, Trigger.MANUAL, at)


def numbers(jobs):
    return [j.job_no for j in jobs]


def test_new_auto_replaces_only_waiting_auto():
    slots = JobSlots()
    assert slots.put(manual(1)) == [] and slots.put(auto(2)) == []
    assert numbers(slots.put(auto(3))) == [2]
    assert [slots.take(0).job_no, slots.take(0).job_no, slots.take(0)] == [1, 3, None]


def test_manual_replaces_manual_and_earlier_auto():
    slots = JobSlots()
    slots.put(manual(1))
    slots.put(auto(2))
    assert numbers(slots.put(manual(3))) == [1, 2]
    assert slots.take(0).job_no == 3


def test_manual_keeps_auto_captured_later():
    slots = JobSlots()
    slots.put(auto(1, at=9.0))
    assert slots.put(manual(2, at=5.0)) == []
    assert [slots.take(0).job_no, slots.take(0).job_no] == [2, 1]


def test_design_example_order():
    """business-logic-model.md 의 순서 예시: 대사 2 는 버려지고 1 → 3 (일부) → 3 순서."""
    slots = JobSlots()
    slots.put(auto(1))
    done = [slots.take(0).job_no]
    slots.put(auto(2))
    assert numbers(slots.put(manual(3))) == [2]
    slots.put(auto(4))
    done += [slots.take(0).job_no, slots.take(0).job_no]
    assert done == [1, 3, 4]


def test_close_wakes_waiting_thread_and_refuses_jobs():
    slots = JobSlots()
    got = []
    thread = threading.Thread(target=lambda: got.append(slots.take(10)))
    thread.start()
    time.sleep(0.05)
    slots.close()
    thread.join(1)
    assert got == [None] and slots.closed
    late = auto(1)
    assert slots.put(late) == [late] and slots.take(0) is None


def test_wait_manual_sees_each_press_once():
    slots = JobSlots()
    assert not slots.wait_manual(0)
    slots.put(auto(1))
    assert not slots.wait_manual(0)
    slots.put(manual(2))
    assert slots.wait_manual(0) and not slots.wait_manual(0)
    assert slots.take(0).job_no == 2
