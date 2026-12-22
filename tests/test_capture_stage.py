"""CaptureStage 시험 (AC-07-1 ~ 3, AC-13-1, BR-U1-14, 21, 31, 32, 36, 62, 63, PU1-P2)."""

from __future__ import annotations

import threading
import time

import pytest

from screen_translator.pipeline.capture_stage import CaptureStage
from screen_translator.pipeline.jobs import Trigger
from screen_translator.pipeline.slots import JobSlots
from tests.fakes import FakeFrameSource
from tests.screens import SPEC, screen


class Watcher:
    def __init__(self):
        self.frames, self.keys = [], []

    def on_frame(self, frame):
        self.frames.append(frame.no)

    def on_hotkey(self, pressed_at):
        self.keys.append(pressed_at)


def make():
    source, slots, watcher = FakeFrameSource(), JobSlots(), Watcher()
    return CaptureStage(source, slots, observers=(watcher,)), source, slots, watcher


def test_hotkey_translates_latest_frame_with_pressed_time():
    stage, source, slots, watcher = make()
    source.push("old", 1.0)
    source.push("new", 2.0)
    stage.request_manual(2.05)
    stage.step(0)
    job = slots.take(0)
    assert (job.trigger, job.frame.image, job.started_at) == (Trigger.MANUAL, "new", 2.05)
    assert job.dialogue_id is None and not job.partial
    assert watcher.keys == [2.05]


def test_hotkey_without_game_window_is_ignored():
    stage, source, slots, watcher = make()
    stage.request_manual(1.0)
    stage.step(0)
    assert slots.take(0) is None
    source.push("later", 2.0)
    stage.step(0)
    assert slots.take(0) is None  # 창을 찾은 뒤에 뒤늦게 번역하지 않음
    assert watcher.keys == [1.0]


def test_each_frame_is_processed_once():
    stage, source, _, watcher = make()
    source.push("a", 1.0)
    for _ in range(3):
        stage.step(0)
    source.push("b", 1.1)
    source.push("c", 1.2)
    stage.step(0)
    assert watcher.frames == [1, 3] and source.ticks == 4


def test_only_latest_hotkey_waits():
    stage, source, slots, _ = make()
    source.push("a", 1.0)
    for at in (1.1, 1.2, 1.3):
        stage.request_manual(at)
    stage.step(0)
    assert slots.take(0).started_at == 1.3 and slots.take(0) is None


def test_error_in_one_frame_does_not_stop_the_thread():
    stage, source, slots, _ = make()
    stop = threading.Event()
    failures = []

    def broken(frame):
        failures.append(frame.no)
        raise RuntimeError("boom")

    stage.process_frame = broken
    thread = threading.Thread(target=stage.run, args=(stop,), daemon=True)
    thread.start()
    source.push("a", 1.0)
    time.sleep(0.25)
    stage.request_manual(1.1)
    assert slots.take(2) is not None and failures == [1]
    stop.set()
    thread.join(2)
    assert not thread.is_alive() and source.stopped


# ------------------------------------------------------------ 자동 번역


def make_auto():
    source, slots = FakeFrameSource(), JobSlots()
    return CaptureStage(source, slots, auto=SPEC), source, slots


def play(stage, source, images, start=0.0):
    for index, image in enumerate(images):
        source.push(image, start + index * 0.1)
        stage.step(0)


def test_complete_dialogue_becomes_an_auto_job():
    stage, source, slots = make_auto()
    play(stage, source, [screen("HE"), screen("HELLO", icon=True), screen("HELLO", icon=True)])
    job = slots.take(0)
    assert (job.trigger, job.dialogue_id, job.frame.no, job.partial) == (Trigger.AUTO, 1, 3, False)
    assert job.started_at == pytest.approx(0.1)  # 다 나타난 시각부터 잰다
    play(stage, source, [screen("HELLO", icon=True)] * 5, 1.0)
    assert slots.take(0) is None


def test_auto_off_makes_no_job():
    stage, source, slots, _ = make()
    play(stage, source, [screen("HELLO", icon=True)] * 3)
    assert slots.take(0) is None


def test_manual_while_appearing_then_final_auto():
    stage, source, slots = make_auto()
    play(stage, source, [screen("HE")])
    stage.request_manual(0.05)
    stage.step(0)
    partial = slots.take(0)
    play(stage, source, [screen("HELLO", icon=True)] * 2, 0.1)
    final = slots.take(0)
    assert partial.partial and partial.trigger is Trigger.MANUAL
    assert final.trigger is Trigger.AUTO and final.dialogue_id == partial.dialogue_id


def test_manual_on_complete_dialogue_replaces_the_waiting_auto_job():
    stage, source, slots = make_auto()
    play(stage, source, [screen("HELLO", icon=True)] * 2)
    stage.request_manual(0.3)
    stage.step(0)
    job = slots.take(0)
    assert job.trigger is Trigger.MANUAL and job.dialogue_id == 1 and not job.partial
    assert slots.take(0) is None
    play(stage, source, [screen(), *[screen("HELLO", icon=True)] * 3], 1.0)
    assert slots.take(0) is None  # 이미 처리한 대사


def test_auto_job_dropped_by_a_hotkey_in_a_menu_is_requested_again():
    stage, source, slots = make_auto()
    play(stage, source, [screen("HELLO", icon=True)] * 2 + [screen()])
    stage.request_manual(0.3)
    stage.step(0)
    assert slots.take(0).dialogue_id is None  # 메뉴 화면의 수동 작업. 대사 1 은 버려짐
    assert slots.take(0) is None
    play(stage, source, [screen("HELLO", icon=True)] * 2, 1.0)
    assert slots.take(0).dialogue_id == 1


def test_failed_dialogue_is_requested_again_after_it_reappears():
    stage, source, slots = make_auto()
    play(stage, source, [screen("HELLO", icon=True)] * 2)
    assert slots.take(0).dialogue_id == 1
    stage.notify_failed(1)
    play(stage, source, [screen("HELLO", icon=True)] * 3, 1.0)
    assert slots.take(0) is None
    play(stage, source, [screen(), *[screen("HELLO", icon=True)] * 2], 2.0)
    assert slots.take(0).dialogue_id == 1


def test_restarted_capture_does_not_translate_the_same_dialogue():
    stage, source, slots = make_auto()
    play(stage, source, [screen("HELLO", icon=True)] * 2)
    slots.take(0)
    stage.reset_detection()
    play(stage, source, [screen("HELLO", icon=True)] * 3, 1.0)
    assert slots.take(0) is None


def test_hotkey_uses_a_frame_that_was_judged():
    """깨우기와 새 화면이 겹쳐도 번역할 화면을 먼저 판정한다."""
    stage, source, slots = make_auto()
    play(stage, source, [screen("HELLO", icon=True)] * 2)
    slots.take(0)
    source.push(screen("~~~~~~~~"), 0.2)
    stage.request_manual(0.25)
    stage.step(0)
    job = slots.take(0)
    assert job.frame.no == 3 and job.dialogue_id == 2 and job.partial
