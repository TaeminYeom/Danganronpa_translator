"""S2 ControlService: 단축키를 동작으로 바꾼다. U1 은 "지금 화면 번역" 하나 (AC-13-1)."""

from __future__ import annotations

from typing import Callable

from screen_translator.config.models import Hotkey, HotkeySettings
from screen_translator.control.hotkeys import HotkeyManager
from screen_translator.display.messages import DisplayQueue, StatusKind

TRANSLATE_NOW = "translate_now"


class ControlService:
    def __init__(
        self, hotkeys: HotkeyManager, display: DisplayQueue, request_manual: Callable[[float], None]
    ) -> None:
        self._hotkeys = hotkeys
        self._display = display
        self._request_manual = request_manual

    def start(self, settings: HotkeySettings) -> None:
        self._hotkeys.register({TRANSLATE_NOW: settings.translate_now}, self.on_action, self._on_error)

    def on_action(self, action: str, pressed_at: float) -> None:
        if action == TRANSLATE_NOW:
            self._request_manual(pressed_at)

    def _on_error(self, key: Hotkey) -> None:
        self._display.show_status(StatusKind.HOTKEY_ERROR, detail=key.text)
