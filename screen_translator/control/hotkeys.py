"""C13 HotkeyManager: 게임에 포커스가 있어도 눌리는 단축키 (PU1-SE4, BR-U1-35, 65).

Windows `RegisterHotKey` 로 지정한 키만 등록한다. 다른 키 입력은 보지 않는다.
알림은 등록한 스레드로만 오므로 전용 스레드가 등록 · 받기 · 해제를 모두 맡는다.
"""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes
from typing import Callable, Mapping

from screen_translator.config.models import Hotkey

log = logging.getLogger(__name__)

_MOD_NOREPEAT = 0x4000  # 누르고 있어도 한 번만 알림
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.PeekMessageW.argtypes = [*_user32.GetMessageW.argtypes, wintypes.UINT]
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class HotkeyManager:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._thread_id = 0

    def register(
        self,
        bindings: Mapping[str, Hotkey],
        on_action: Callable[[str, float], None],
        on_error: Callable[[Hotkey], None],
    ) -> None:
        """동작 이름 ↔ 키를 등록한다. on_action(동작, 누른 시각) 은 단축키 스레드에서 불린다."""
        self.unregister_all()
        ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(dict(bindings), on_action, on_error, ready), name="hotkey", daemon=True
        )
        self._thread.start()
        ready.wait(2)

    def signal_stop(self) -> None:
        if self._thread_id:
            _user32.PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)

    def join(self, timeout_s: float) -> bool:
        if self._thread is None:
            return True
        self._thread.join(max(0.0, timeout_s))
        return not self._thread.is_alive()

    def unregister_all(self) -> None:
        self.signal_stop()
        self.join(1)

    def _run(self, bindings, on_action, on_error, ready: threading.Event) -> None:
        message = wintypes.MSG()
        _user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # 이 스레드의 메시지 칸을 먼저 만든다
        self._thread_id = _kernel32.GetCurrentThreadId()
        actions: dict[int, str] = {}
        try:
            for number, (action, key) in enumerate(bindings.items(), start=1):
                if _user32.RegisterHotKey(None, number, key.modifiers | _MOD_NOREPEAT, key.vk):
                    actions[number] = action
                else:
                    log.error("단축키 %s 를 등록할 수 없음 (Windows 오류 %d)", key.text, ctypes.get_last_error())
                    on_error(key)
            ready.set()
            while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == _WM_HOTKEY and message.wParam in actions:
                    pressed_at = time.perf_counter()
                    try:
                        on_action(actions[message.wParam], pressed_at)
                    except Exception:
                        log.exception("단축키 처리 중 오류", extra={"repeat_key": "hotkey"})
        finally:
            ready.set()
            self._thread_id = 0
            for number in actions:
                _user32.UnregisterHotKey(None, number)
