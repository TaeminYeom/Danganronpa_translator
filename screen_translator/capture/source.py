"""캡처의 공통 자료형과 인터페이스 (C02). 캡처 라이브러리를 바꾸면 `FrameSource` 구현만 새로 만든다."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True, eq=False)
class Frame:
    """캡처한 게임 화면 1장. image 는 기준 크기로 맞춘 RGB 배열 (높이, 너비, 3)."""

    no: int  # 새 화면마다 1씩 커짐
    image: Any
    captured_at: float  # time.perf_counter 기준 (초)


class FrameSource(Protocol):
    def wait_new(self, after_no: int, timeout_s: float) -> Frame | None:
        """after_no 뒤의 가장 최근 화면. 시간 안에 없거나 깨우면 None. 같은 화면은 다시 주지 않는다 (PU1-P2)."""
        ...

    def latest(self) -> Frame | None: ...

    def wake(self) -> None:
        """기다리는 쪽을 바로 깨운다 (단축키, 종료)."""
        ...

    def tick(self) -> None:
        """창 확인 · 다시 시작 같은 주기적인 일. 캡처 스레드가 화면을 기다리기 전마다 부른다."""
        ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


class LatestFrame:
    """가장 최근 화면 1장만 두는 칸 (PU1-P1). 늦어지면 사이 화면은 덮어써서 건너뛴다."""

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._frame: Frame | None = None
        self._no = 0
        self._wakes = 0

    def publish(self, image: Any, captured_at: float) -> None:
        with self._changed:
            self._no += 1
            self._frame = Frame(self._no, image, captured_at)
            self._changed.notify_all()

    def clear(self) -> None:
        """게임 창이 없어짐: 옛 화면을 쓰지 않게 비운다. 번호는 이어진다."""
        with self._changed:
            self._frame = None

    def latest(self) -> Frame | None:
        with self._changed:
            return self._frame

    def wake(self) -> None:
        with self._changed:
            self._wakes += 1
            self._changed.notify_all()

    def wait_new(self, after_no: int, timeout_s: float) -> Frame | None:
        with self._changed:
            # 기다리기 전에 온 깨우기도 놓치지 않는다
            self._changed.wait_for(lambda: self._wakes or self._is_new(after_no), timeout_s)
            woken, self._wakes = self._wakes, 0
            return self._frame if not woken and self._is_new(after_no) else None

    def _is_new(self, after_no: int) -> bool:
        return self._frame is not None and self._frame.no > after_no
