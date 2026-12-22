"""S2 ControlService: 단축키를 동작으로 바꾼다 (AC-12-1 ~ 3, AC-13-1 ~ 3, U3 흐름 5).

자동 번역의 켜짐 · 꺼짐은 여기에 둔다. 단축키 스레드와 설정 감시 스레드가 함께 바꾸므로 잠금을 쓴다.
"""

from __future__ import annotations

import threading
from typing import Callable, Protocol

from screen_translator.config.models import Hotkey, HotkeySettings
from screen_translator.control.hotkeys import HotkeyManager
from screen_translator.display.messages import DisplayQueue, StatusKind
from screen_translator.pipeline.last_dialogue import LastDialogue, LastDialogueHolder

TOGGLE_AUTO, TRANSLATE_NOW, IMPROVE, TOGGLE_SOURCE = "toggle_auto", "translate_now", "improve", "toggle_source"
# 동작 → 번역 창 안내에 쓰는 표시 옵션의 이름
_LABELS = {
    TOGGLE_AUTO: "auto_hotkey",
    TRANSLATE_NOW: "hotkey",
    IMPROVE: "improve_hotkey",
    TOGGLE_SOURCE: "source_hotkey",
}


class CaptureControl(Protocol):
    """단축키가 캡처 쪽에 맡기는 일 (CaptureStage)."""

    def request_manual(self, pressed_at: float) -> None: ...

    def request_improve(self, pressed_at: float, target: LastDialogue | None) -> None: ...

    def set_auto(self, enabled: bool) -> None: ...


def _bindings(settings: HotkeySettings) -> dict[str, Hotkey]:
    return {action: getattr(settings, action) for action in _LABELS}


class ControlService:
    def __init__(
        self,
        hotkeys: HotkeyManager,
        display: DisplayQueue,
        stage: CaptureControl,
        last: LastDialogueHolder,
        *,
        auto: bool = False,
    ) -> None:
        self._hotkeys = hotkeys
        self._display = display
        self._stage = stage
        self._last = last
        self._auto = auto
        self._lock = threading.Lock()
        self._actions: dict[str, Callable[[float], None]] = {
            TOGGLE_AUTO: lambda _: self._toggle_auto(),
            TRANSLATE_NOW: stage.request_manual,
            # 누른 순간의 최근 대사를 작업에 붙인다 (PU3-A1)
            IMPROVE: lambda pressed_at: stage.request_improve(pressed_at, last.current),
            TOGGLE_SOURCE: lambda _: display.toggle_source(),
        }

    def start(self, settings: HotkeySettings) -> None:
        failed: list[Hotkey] = []
        self._hotkeys.register(_bindings(settings), self.on_action, failed.append)
        self._show_errors(failed)

    def change_hotkeys(self, settings: HotkeySettings) -> None:
        """설정이 바뀜: 바뀐 동작만 다시 등록하고 안내를 지금 등록된 키로 맞춘다 (BR-U3-75, 77)."""
        self._show_errors(self._hotkeys.update(_bindings(settings)))
        active = self._hotkeys.keys
        self._display.update_options(**{_LABELS[action]: key.text for action, key in active.items()})

    def on_action(self, action: str, pressed_at: float) -> None:
        if action in self._actions:
            self._actions[action](pressed_at)

    def set_auto(self, enabled: bool) -> None:
        with self._lock:
            self._switch(enabled)

    def _toggle_auto(self) -> None:
        with self._lock:
            self._switch(not self._auto)

    def _switch(self, enabled: bool) -> None:
        self._auto = enabled
        self._display.update_options(auto_enabled=enabled)
        self._stage.set_auto(enabled)

    def _show_errors(self, failed: list[Hotkey]) -> None:
        names = ", ".join(key.text for key in failed)
        self._display.show_status(StatusKind.HOTKEY_ERROR, bool(failed), detail=names)
