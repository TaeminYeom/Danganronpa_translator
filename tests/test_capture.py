"""캡처 시험 (AC-03-1, BR-U1-60 ~ 62, 67 ~ 69, PU1-R4, P1 ~ P3). 실제 캡처는 게임을 켜고 확인한다 (Step 10)."""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from screen_translator.capture.source import LatestFrame
from screen_translator.capture.supervisor import CaptureSupervisor
from screen_translator.capture.window_capturer import fit_to_base
from screen_translator.capture.window_finder import WindowInfo, client_crop, find_window
from tests.fakes import FakeCapturer, FakeClock

# --------------------------------------------------------------- 최신 1장


def test_only_latest_frame_is_kept_and_never_given_twice():
    frames = LatestFrame()
    for n in range(3):
        frames.publish(f"image{n}", float(n))
    frame = frames.wait_new(0, 0)
    assert (frame.no, frame.image) == (3, "image2")
    assert frames.wait_new(frame.no, 0) is None  # 같은 화면은 다시 주지 않음
    assert frames.latest() is frame


def test_wait_returns_when_frame_arrives_or_woken():
    frames = LatestFrame()
    threading.Timer(0.05, lambda: frames.publish("x", 1.0)).start()
    assert frames.wait_new(0, 5).image == "x"
    threading.Timer(0.05, frames.wake).start()
    start = time.perf_counter()
    assert frames.wait_new(1, 5) is None
    assert time.perf_counter() - start < 1


def test_wake_before_waiting_is_not_lost():
    frames = LatestFrame()
    frames.wake()
    start = time.perf_counter()
    assert frames.wait_new(0, 5) is None
    assert time.perf_counter() - start < 1


def test_clear_forgets_image_but_numbers_continue():
    frames = LatestFrame()
    frames.publish("a", 1.0)
    frames.clear()
    assert frames.latest() is None and frames.wait_new(0, 0) is None
    frames.publish("b", 2.0)
    assert frames.latest().no == 2


# --------------------------------------------------------------- 크기 맞춤


def bgra(width: int, height: int) -> np.ndarray:
    image = np.zeros((height, width, 4), np.uint8)
    image[..., 0], image[..., 1], image[..., 2], image[..., 3] = 10, 20, 30, 255
    return image


@pytest.mark.parametrize("size", [(3840, 2160), (2560, 1440), (1280, 720)])
def test_fit_to_base_size_and_rgb_order(size):
    source = bgra(*size)
    out = fit_to_base(source, None, (2560, 1440))
    assert out.shape == (1440, 2560, 3) and tuple(out[700, 1000]) == (30, 20, 10)
    assert not np.shares_memory(out, source)  # 라이브러리 메모리를 붙잡지 않음


def test_title_bar_is_removed():
    source = bgra(220, 130)
    source[:30] = 255  # 제목 줄
    crop = client_crop((100, 100, 220, 130), (110, 130, 200, 90))
    assert crop == (10, 30, 200, 90)
    out = fit_to_base(source, crop, (200, 90))
    assert out.shape == (90, 200, 3) and out.max() == 30


def test_borderless_window_needs_no_crop_and_stale_crop_is_ignored():
    assert client_crop((0, 0, 3840, 2160), (0, 0, 3840, 2160)) is None
    assert fit_to_base(bgra(100, 100), (50, 50, 200, 200), (100, 100)).shape == (100, 100, 3)


def test_find_window_by_program_name():
    assert find_window("no_such_program_12345.exe") is None


# --------------------------------------------------------------- 창 찾기 · 끊김


class Rig:
    def __init__(self, window: WindowInfo | None = WindowInfo(1, False, None), monitor: int | None = None):
        self.clock, self.frames, self.capturer = FakeClock(), LatestFrame(), FakeCapturer()
        self.window = window
        self.events: list = []
        self.supervisor = CaptureSupervisor(
            self.frames, self.capturer,
            find=None if monitor else (lambda: self.window), monitor=monitor,
            on_searching=lambda active: self.events.append(("searching", active)),
            on_stalled=lambda active: self.events.append(("stalled", active)),
            on_opened=lambda: self.events.append("opened"),
            clock=self.clock,
        )  # fmt: skip

    def run(self, seconds: float, *, frames: bool = False) -> None:
        for _ in range(round(seconds * 10)):
            self.clock.advance(0.1)
            if frames:
                self.frames.publish("x", self.clock())
            self.supervisor.tick()


def test_searches_every_second_and_opens_when_found():
    rig = Rig(window=None)
    rig.supervisor.start()
    rig.run(2)
    assert rig.events == [("searching", True)] and rig.capturer.opened == []
    rig.window = WindowInfo(5, False, (1, 2, 3, 4))
    rig.run(1.1)
    assert rig.capturer.opened == [{"hwnd": 5, "crop": (1, 2, 3, 4)}]
    assert rig.events[1:] == [("searching", False), "opened"]


@pytest.mark.parametrize("gone", [None, WindowInfo(1, True, None)])
def test_minimized_or_missing_window_stops_and_resumes(gone):
    rig = Rig()
    rig.supervisor.start()
    rig.run(1, frames=True)
    rig.window = gone
    rig.run(1.2)
    assert rig.supervisor.latest() is None and rig.events[-1] == ("searching", True)
    rig.run(10)
    assert len(rig.capturer.opened) == 1  # 최소화된 동안 다시 시작하지 않음
    rig.window = WindowInfo(1, False, None)
    rig.run(1.2)
    assert len(rig.capturer.opened) == 2


def test_log_tells_minimized_from_missing(caplog):
    caplog.set_level("INFO")
    rig = Rig()
    rig.supervisor.start()
    for window in (WindowInfo(1, True, None), WindowInfo(1, False, None), None):
        rig.window = window
        rig.run(1.2, frames=True)
    assert [r.message for r in caplog.records][-3:] == ["게임 창이 최소화됨", "게임 창을 찾음", "게임 창을 찾는 중"]


def test_steady_frames_never_restart():
    rig = Rig()
    rig.supervisor.start()
    rig.run(20, frames=True)
    assert len(rig.capturer.opened) == 1 and ("stalled", True) not in rig.events


def test_stall_restarts_after_3_seconds_with_growing_delay():
    rig = Rig()
    rig.supervisor.start()
    rig.run(1, frames=True)
    rig.run(2.8)
    assert len(rig.capturer.opened) == 1
    rig.run(0.4)
    assert len(rig.capturer.opened) == 2 and ("stalled", True) not in rig.events  # 첫 재시작은 바로, 알리지 않음
    opened_at = []
    for _ in range(300):
        before = len(rig.capturer.opened)
        rig.run(0.1)
        if len(rig.capturer.opened) > before:
            opened_at.append(rig.clock())
    gaps = [round(b - a, 1) for a, b in zip(opened_at, opened_at[1:])]
    assert gaps[0] == pytest.approx(5, abs=0.3) and gaps[1] == pytest.approx(8, abs=0.3)  # 3초 + 2초, 3초 + 5초
    assert rig.events.count(("stalled", True)) == 1
    rig.run(9, frames=True)
    assert rig.events[-1] == ("stalled", False)


def test_open_failure_is_retried_not_raised():
    rig = Rig()
    rig.capturer.error = RuntimeError("no capture")
    rig.supervisor.start()
    rig.run(3)
    assert ("stalled", True) in rig.events
    rig.capturer.error = None
    rig.run(6, frames=True)
    assert len(rig.capturer.opened) == 1 and rig.events[-1] == ("stalled", False)


def test_closed_window_is_searched_again_at_once():
    rig = Rig()
    rig.supervisor.start()
    rig.run(0.5, frames=True)
    rig.capturer.closed, rig.window = True, None
    rig.run(0.1)
    assert rig.events[-1] == ("searching", True)


def test_new_window_handle_reopens_and_crop_follows():
    rig = Rig()
    rig.supervisor.start()
    rig.window = WindowInfo(1, False, (0, 30, 100, 100))
    rig.run(1.1, frames=True)
    assert rig.capturer.crop == (0, 30, 100, 100) and len(rig.capturer.opened) == 1
    rig.window = WindowInfo(2, False, None)
    rig.run(1.1, frames=True)
    assert [o["hwnd"] for o in rig.capturer.opened] == [1, 2]


def test_monitor_target_opens_without_window():
    rig = Rig(monitor=2)
    rig.supervisor.start()
    assert rig.capturer.opened == [{"monitor": 2}]


def test_retarget_restarts_with_the_new_window_and_size():
    rig = Rig()
    rig.supervisor.start()
    rig.run(1, frames=True)
    rig.supervisor.retarget(
        find=lambda: WindowInfo(9, False, None), monitor=None, base_size=(1920, 1080), interval_s=0.2
    )
    assert rig.supervisor.latest() is None
    assert rig.capturer.configured == {"base_size": (1920, 1080), "interval_s": 0.2}
    rig.run(0.1)
    assert [o["hwnd"] for o in rig.capturer.opened] == [1, 9] and rig.events[-1] == "opened"
