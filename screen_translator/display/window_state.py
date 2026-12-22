"""번역 창 위치 · 크기 저장 (AC-05-3, frontend-components.md 4장)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class WindowState:
    x: int
    y: int
    width: int
    height: int


class WindowStateStore:
    def __init__(self, path: Path = Path("data/window_state.json")) -> None:
        self._path = Path(path)

    def load(self) -> WindowState | None:
        """저장된 값. 없거나 깨졌으면 None (처음 실행과 같게)."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            values = [data[name] for name in ("x", "y", "width", "height")]
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("창 위치 파일을 읽을 수 없어 처음 위치를 씀: %r", exc)
            return None
        if any(isinstance(v, bool) or not isinstance(v, int) for v in values) or min(values[2:]) <= 0:
            log.warning("창 위치 파일의 값이 맞지 않아 처음 위치를 씀")
            return None
        return WindowState(*values)

    def save(self, state: WindowState) -> None:
        """임시 파일에 쓴 뒤 바꿔 넣어, 도중에 꺼져도 파일이 깨지지 않게 한다."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(state)), encoding="utf-8")
        os.replace(temporary, self._path)


def place_window(saved: WindowState | None, screens: Sequence[WindowState]) -> WindowState:
    """창을 둘 자리. screens 의 첫 번째가 주 모니터."""
    if saved is not None and any(_title_visible(saved, screen) for screen in screens):
        return saved
    screen = next((s for s in screens if s.height > s.width), screens[0])
    width, height = round(screen.width * 0.9), round(screen.height * 0.4)
    return WindowState(
        screen.x + (screen.width - width) // 2, screen.y + (screen.height - height) // 2, width, height
    )


def _title_visible(window: WindowState, screen: WindowState) -> bool:
    """창 위쪽이 화면에 보여 마우스로 옮길 수 있는지."""
    overlap = min(window.x + window.width, screen.x + screen.width) - max(window.x, screen.x)
    return overlap >= min(100, window.width) and screen.y <= window.y <= screen.y + screen.height - 50
