"""한 번만 실행 (PU1-R8, BR-U1-08). 앱과 녹화 도구가 같은 이름을 쓴다."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

_ERROR_ALREADY_EXISTS = 183
_NAME = "Local\\screen_translator"

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class SingleInstance:
    """Windows 뮤텍스. 프로그램이 비정상 종료해도 Windows 가 풀어 준다."""

    def __init__(self, name: str = _NAME) -> None:
        self._name = name
        self._handle: int | None = None

    def acquire(self) -> bool:
        """이미 실행 중이면 False."""
        handle = _kernel32.CreateMutexW(None, False, self._name)
        exists = ctypes.get_last_error() == _ERROR_ALREADY_EXISTS
        if handle and exists:
            _kernel32.CloseHandle(handle)
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle:
            _kernel32.CloseHandle(self._handle)
            self._handle = None
