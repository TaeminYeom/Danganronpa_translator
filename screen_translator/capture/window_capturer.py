"""C02 WindowCapturer: `windows-capture` 로 게임 창 · 모니터를 계속 캡처한다 (PU1-P1, P3).

라이브러리는 이 파일 안에서만 쓴다. 화면을 받는 함수는 라이브러리가 만든 스레드에서 불린다.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable

import cv2
import numpy as np

from screen_translator.capture.source import LatestFrame
from screen_translator.capture.window_finder import Rect

log = logging.getLogger(__name__)


def fit_to_base(bgra: np.ndarray, crop: Rect | None, base_size: tuple[int, int]) -> np.ndarray:
    """게임 화면만 잘라 기준 크기의 RGB 로 바꾼다 (BR-U1-60, 68). 결과는 항상 새 메모리."""
    height, width = bgra.shape[:2]
    if crop is not None:
        x, y, w, h = crop
        # 창 크기가 막 바뀌어 자리가 맞지 않으면 자르지 않고 다음 확인을 기다린다
        if x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= width and y + h <= height:
            bgra = bgra[y : y + h, x : x + w]
            height, width = h, w
    if (width, height) != base_size:
        shrink = width >= base_size[0] and height >= base_size[1]
        bgra = cv2.resize(bgra, base_size, interpolation=cv2.INTER_AREA if shrink else cv2.INTER_LINEAR)
    return cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGB)


class WindowCapturer:
    def __init__(
        self,
        frames: LatestFrame,
        *,
        base_size: tuple[int, int],
        interval_s: float,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._frames = frames
        self._base_size = base_size
        self._interval_ms = max(1, round(interval_s * 1000))
        self._clock = clock
        self._control: Any = None
        self._session = 0
        self.crop: Rect | None = None
        self.closed = False  # 캡처하던 창이 닫힘

    def configure(self, *, base_size: tuple[int, int], interval_s: float) -> None:
        """다음에 여는 캡처부터 쓴다. 닫은 상태에서 부른다."""
        self._base_size = base_size
        self._interval_ms = max(1, round(interval_s * 1000))

    def open(self, *, hwnd: int | None = None, monitor: int | None = None, crop: Rect | None = None) -> None:
        from windows_capture import WindowsCapture

        self.close()
        self.crop = crop
        self.closed = False
        session, base_size = self._session, self._base_size
        capture = WindowsCapture(
            cursor_capture=False,
            draw_border=False,
            minimum_update_interval=self._interval_ms,
            window_hwnd=hwnd,
            monitor_index=monitor,
        )

        def on_frame_arrived(frame: Any, _control: Any) -> None:
            captured_at = self._clock()
            if session != self._session:
                return  # 이미 닫은 캡처에서 늦게 온 화면
            try:
                self._frames.publish(fit_to_base(frame.frame_buffer, self.crop, base_size), captured_at)
            except Exception:
                log.exception("화면을 받는 중 오류", extra={"repeat_key": "frame"})

        def on_closed() -> None:
            if session == self._session:
                self.closed = True
                self._frames.wake()

        capture.event(on_frame_arrived)
        capture.event(on_closed)
        self._control = capture.start_free_threaded()

    def close(self) -> None:
        self._session += 1
        control, self._control = self._control, None
        if control is not None:
            try:
                control.stop()
            except Exception as exc:
                log.warning("캡처 정지 중 오류: %s", exc, extra={"repeat_key": "capture stop"})
