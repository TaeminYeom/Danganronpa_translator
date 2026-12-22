"""C13 HotkeyManager: 게임에 포커스가 있어도 눌리는 단축키 (PU1-SE4, BR-U1-35, 65).

Windows `RegisterHotKey` 로 지정한 키만 등록한다. 다른 키 입력은 보지 않는다.
알림은 등록한 스레드로만 오므로 전용 스레드가 등록 · 받기 · 해제를 모두 맡는다.
"""

from __future__ import annotations

import ctypes
import logging
import queue
import threading
import time
from ctypes import wintypes
from typing import Callable, Mapping

from screen_translator.config.models import Hotkey

log = logging.getLogger(__name__)

_MOD_NOREPEAT = 0x4000  # 누르고 있어도 한 번만 알림
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012
_WM_APP = 0x8000  # 다른 스레드가 맡긴 일이 있음

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.PeekMessageW.argtypes = [*_user32.GetMessageW.argtypes, wintypes.UINT]
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class HotkeyTable:
    """동작마다 등록된 키. 등록 함수는 밖에서 받는다. 단축키 스레드에서만 쓴다."""

    def __init__(self, register: Callable[[int, Hotkey], bool], unregister: Callable[[int], None]) -> None:
        self._register = register
        self._unregister = unregister
        self._numbers: dict[str, int] = {}  # 동작 → 등록 번호. 한 번 정하면 바꾸지 않는다
        self._keys: dict[str, Hotkey] = {}  # 지금 등록된 것

    @property
    def keys(self) -> dict[str, Hotkey]:
        return dict(self._keys)

    def action(self, number: int) -> str | None:
        return next((a for a, n in self._numbers.items() if n == number and a in self._keys), None)

    def apply(self, wanted: Mapping[str, Hotkey]) -> list[Hotkey]:
        """바뀐 동작만 다시 등록한다. 안 되면 그 동작은 이전 키로 되돌린다 (BR-U3-77).

        돌려주는 값: 등록하지 못한 새 키.
        """

        def same(a: Hotkey | None, b: Hotkey) -> bool:
            return a is not None and (a.modifiers, a.vk) == (b.modifiers, b.vk)

        changed = {a: k for a, k in wanted.items() if not same(self._keys.get(a), k)}
        # 두 동작의 키를 서로 바꾸는 경우를 위해 바뀐 것을 모두 푼 뒤 등록한다
        before = {a: self._keys[a] for a in changed if a in self._keys}
        for action in before:
            self._release(action)
        failed = [(a, k) for a, k in changed.items() if not self._add(a, k)]
        for action, _ in failed:
            if action in before:
                self._add(action, before[action])
        return [key for _, key in failed]

    def _add(self, action: str, key: Hotkey) -> bool:
        number = self._numbers.setdefault(action, len(self._numbers) + 1)
        done = self._register(number, key)
        if done:
            self._keys[action] = key
        return done

    def _release(self, action: str) -> None:
        del self._keys[action]
        self._unregister(self._numbers[action])

    def clear(self) -> None:
        for action in list(self._keys):
            self._release(action)


def _register(number: int, key: Hotkey) -> bool:
    if _user32.RegisterHotKey(None, number, key.modifiers | _MOD_NOREPEAT, key.vk):
        return True
    log.error("단축키 %s 를 등록할 수 없음 (Windows 오류 %d)", key.text, ctypes.get_last_error())
    return False


def _unregister(number: int) -> None:
    _user32.UnregisterHotKey(None, number)


class HotkeyManager:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._table = HotkeyTable(_register, _unregister)
        self._tasks: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()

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

    @property
    def keys(self) -> dict[str, Hotkey]:
        """지금 등록된 동작 → 키."""
        return self._table.keys

    def update(self, bindings: Mapping[str, Hotkey]) -> list[Hotkey]:
        """바뀐 동작만 다시 등록하고, 등록하지 못한 새 키를 돌려준다. 다른 스레드에서 부른다."""
        failed: list[Hotkey] = []
        done = threading.Event()

        def task() -> None:
            try:
                failed.extend(self._table.apply(bindings))
            finally:
                done.set()

        self._tasks.put(task)
        if not self._thread_id or not _user32.PostThreadMessageW(self._thread_id, _WM_APP, 0, 0):
            return []  # 종료하는 중
        done.wait(2)
        return failed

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
        try:
            for key in self._table.apply(bindings):
                on_error(key)
            ready.set()
            while _user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                action = self._table.action(message.wParam) if message.message == _WM_HOTKEY else None
                if message.message == _WM_APP or action is not None:
                    pressed_at = time.perf_counter()
                    try:
                        if action is None:
                            self._run_tasks()
                        else:
                            on_action(action, pressed_at)
                    except Exception:
                        log.exception("단축키 처리 중 오류", extra={"repeat_key": "hotkey"})
        finally:
            ready.set()
            self._thread_id = 0
            self._table.clear()

    def _run_tasks(self) -> None:
        while True:
            try:
                task = self._tasks.get_nowait()
            except queue.Empty:
                return
            task()
