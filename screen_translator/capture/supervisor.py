"""게임 창 찾기 → 캡처 시작 → 끊김 감지 → 다시 시작 (PU1-R4, BR-U1-61, 62, 69).

`tick()` 을 캡처 스레드가 자주 부른다. 시계를 밖에서 받아 기다리지 않고 시험할 수 있다.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Protocol

from screen_translator.capture.source import Frame, LatestFrame
from screen_translator.capture.window_finder import Rect, WindowInfo

log = logging.getLogger(__name__)

SEARCH_INTERVAL_S = 1.0
STALL_S = 3.0
RETRY_DELAYS_S = (0.0, 1.0, 2.0, 5.0)


class Capturer(Protocol):
    crop: Rect | None
    closed: bool

    def open(self, *, hwnd: int | None = None, monitor: int | None = None, crop: Rect | None = None) -> None: ...

    def close(self) -> None: ...

    def configure(self, *, base_size: tuple[int, int], interval_s: float) -> None: ...


class CaptureSupervisor:
    """`FrameSource` 구현. 창이 없는 동안에는 `latest()` 가 None 이다."""

    def __init__(
        self,
        frames: LatestFrame,
        capturer: Capturer,
        *,
        find: Callable[[], WindowInfo | None] | None,
        monitor: int | None = None,
        on_searching: Callable[[bool], None] = lambda active: None,
        on_stalled: Callable[[bool], None] = lambda active: None,
        on_opened: Callable[[], None] = lambda: None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._frames = frames
        self._capturer = capturer
        self._find = find  # None = 모니터 캡처 (창을 찾지 않음)
        self._monitor = monitor
        self._on_searching = on_searching
        self._on_stalled = on_stalled
        self._on_opened = on_opened
        self._clock = clock
        self._window: WindowInfo | None = None
        self._open = False
        self._opened_at = 0.0
        self._next_look = 0.0
        self._next_open = 0.0
        self._failures = 0
        self._searching: bool | None = None
        self._stalled = False

    # ------------------------------------------------------------ FrameSource

    def start(self) -> None:
        self.tick()

    def stop(self) -> None:
        self._close()

    def wait_new(self, after_no: int, timeout_s: float) -> Frame | None:
        return self._frames.wait_new(after_no, timeout_s)

    def latest(self) -> Frame | None:
        return self._frames.latest()

    def wake(self) -> None:
        self._frames.wake()

    def retarget(
        self,
        *,
        find: Callable[[], WindowInfo | None] | None,
        monitor: int | None,
        base_size: tuple[int, int],
        interval_s: float,
    ) -> None:
        """캡처 대상 · 주기를 바꾸고 캡처를 다시 시작한다. 캡처 스레드에서 부른다 (BR-U3-75)."""
        self._close()
        self._capturer.configure(base_size=base_size, interval_s=interval_s)
        self._find, self._monitor = find, monitor
        self._window = None
        self._failures = 0
        self._next_look = self._next_open = 0.0
        self._set_stalled(False)

    # ------------------------------------------------------------------ 상태

    def tick(self) -> None:
        now = self._clock()
        if self._open and self._capturer.closed:
            self._close()
            self._next_look = now
        if now >= self._next_look:
            self._next_look = now + SEARCH_INTERVAL_S
            self._look()
        if self._searching:
            return
        if self._open:
            self._check_stall(now)
        if not self._open and now >= self._next_open:
            self._try_open(now)

    def _look(self) -> None:
        window = self._find() if self._find else WindowInfo(0, False, None)
        if window is None or window.minimized:
            self._close()
            self._window = None
            self._failures = 0
            self._next_open = 0.0
            self._set_stalled(False)
            self._set_searching(True, "게임 창을 찾는 중" if window is None else "게임 창이 최소화됨")
            return
        if self._window is not None and window.hwnd != self._window.hwnd:
            self._close()
        self._window = window
        self._capturer.crop = window.crop
        self._set_searching(False, "게임 창을 찾음")

    def _check_stall(self, now: float) -> None:
        frame = self._frames.latest()
        if frame is not None and self._failures:
            self._failures = 0
            self._set_stalled(False)
        last = max(self._opened_at, frame.captured_at if frame else 0.0)
        if now - last >= STALL_S:
            log.warning("%g초 동안 새 화면이 없어 캡처를 다시 시작", STALL_S, extra={"repeat_key": "stall"})
            self._close()
            self._failed(now)

    def _try_open(self, now: float) -> None:
        window = self._window
        assert window is not None
        try:
            if self._find is None:
                self._capturer.open(monitor=self._monitor)
            else:
                self._capturer.open(hwnd=window.hwnd, crop=window.crop)
        except Exception as exc:
            log.warning("캡처를 시작하지 못함: %s", exc, extra={"repeat_key": "capture open"})
            self._failed(now)
            return
        self._open = True
        self._opened_at = now
        self._on_opened()

    def _failed(self, now: float) -> None:
        delay = RETRY_DELAYS_S[min(self._failures, len(RETRY_DELAYS_S) - 1)]
        self._failures += 1
        self._next_open = now + delay
        if self._failures >= 2:  # 다시 시작해도 안 되면 알린다
            self._set_stalled(True)

    def _close(self) -> None:
        if self._open:
            self._open = False
            self._capturer.close()
        self._frames.clear()

    def _set_searching(self, active: bool, reason: str) -> None:
        if active != self._searching:
            self._searching = active
            log.info(reason)
            self._on_searching(active)

    def _set_stalled(self, active: bool) -> None:
        if active != self._stalled:
            self._stalled = active
            self._on_stalled(active)
