"""게임 창 찾기 (BR-U1-61, 67). Windows 기능을 `ctypes` 로 부르는 것은 이 파일 안에서만 한다.

창 제목이 아니라 프로그램 파일 이름으로 찾아, 제목에 게임 이름이 든 다른 창을 잡지 않는다.
좌표는 모니터 배율을 직접 처리하는 프로세스 기준이다 (Qt 가 시작할 때 설정함).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

Rect = tuple[int, int, int, int]  # left, top, width, height

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_DWMWA_EXTENDED_FRAME_BOUNDS = 9

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_dwmapi = ctypes.WinDLL("dwmapi")
_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_user32.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
]  # fmt: skip
_dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    minimized: bool
    crop: Rect | None  # 캡처한 창 그림에서 게임 화면의 자리. None = 전체


def client_crop(bounds: Rect, client: Rect) -> Rect | None:
    """창 테두리 (bounds) 안에서 게임 화면 (client) 의 자리. 테두리 없는 창이면 None."""
    if bounds == client:
        return None
    return client[0] - bounds[0], client[1] - bounds[1], client[2], client[3]


def _process_name(pid: int) -> str:
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value.rsplit("\\", 1)[-1]
    finally:
        _kernel32.CloseHandle(handle)


def _client(hwnd: int) -> Rect:
    rect, origin = wintypes.RECT(), wintypes.POINT(0, 0)
    _user32.GetClientRect(hwnd, ctypes.byref(rect))
    _user32.ClientToScreen(hwnd, ctypes.byref(origin))
    return origin.x, origin.y, rect.right, rect.bottom


def _bounds(hwnd: int) -> Rect | None:
    rect = wintypes.RECT()
    failed = _dwmapi.DwmGetWindowAttribute(
        hwnd, _DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
    )
    if failed:
        return None
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def find_window(process_name: str) -> WindowInfo | None:
    """그 프로그램의 보이는 창 가운데 가장 큰 것. 최소화된 창도 돌려준다."""
    wanted = process_name.lower()
    names: dict[int, str] = {}
    found: list[tuple[int, WindowInfo]] = []

    def visit(hwnd: int, _: int) -> bool:
        if not _user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in names:
            names[pid.value] = _process_name(pid.value).lower()
        if names[pid.value] != wanted:
            return True
        minimized = bool(_user32.IsIconic(hwnd))
        client = _client(hwnd)
        area = client[2] * client[3]
        if minimized or area:
            bounds = _bounds(hwnd)
            crop = client_crop(bounds, client) if bounds and not minimized else None
            found.append((area, WindowInfo(hwnd, minimized, crop)))
        return True

    _user32.EnumWindows(_EnumProc(visit), 0)
    return max(found, key=lambda item: item[0])[1] if found else None
