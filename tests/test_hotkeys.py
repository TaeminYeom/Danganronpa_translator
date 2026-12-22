"""단축키 시험 (AC-13-1, BR-U1-35, 65). 실제 Windows 등록을 쓰되, 아무도 쓰지 않을 키로 한다."""

from __future__ import annotations

import threading

import pytest

from screen_translator.config.models import HotkeySettings, parse_hotkey
from screen_translator.control import hotkeys
from screen_translator.control.hotkeys import HotkeyManager
from screen_translator.control.service import ControlService
from screen_translator.display.messages import DisplayQueue, StatusKind

KEY = parse_hotkey("Ctrl+Alt+Shift+F23")


@pytest.fixture
def manager():
    made = []

    def build():
        made.append(HotkeyManager())
        return made[-1]

    yield build
    for item in made:
        item.unregister_all()


def press(manager: HotkeyManager, number: int = 1) -> None:
    hotkeys._user32.PostThreadMessageW(manager._thread_id, hotkeys._WM_HOTKEY, number, 0)


def test_press_reaches_action_and_errors_do_not_stop_it(manager):
    got, arrived = [], threading.Semaphore(0)

    def on_action(action, pressed_at):
        got.append((action, pressed_at))
        arrived.release()
        if len(got) == 1:
            raise RuntimeError("boom")

    item = manager()
    item.register({"translate_now": KEY}, on_action, lambda key: pytest.fail(key.text))
    press(item)
    press(item, number=99)  # 등록하지 않은 번호
    press(item)
    assert arrived.acquire(timeout=2) and arrived.acquire(timeout=2)
    assert [a for a, _ in got] == ["translate_now"] * 2 and got[0][1] > 0


def test_key_in_use_is_reported_and_released_key_is_free(manager):
    first, second = manager(), manager()
    first.register({"a": KEY}, lambda *a: None, lambda key: pytest.fail(key.text))
    failed = []
    second.register({"a": KEY}, lambda *a: None, failed.append)
    assert failed == [KEY]
    first.unregister_all()
    second.register({"a": KEY}, lambda *a: None, lambda key: pytest.fail(key.text))


def test_stop_ends_thread(manager):
    item = manager()
    item.register({"a": KEY}, lambda *a: None, lambda key: None)
    item.signal_stop()
    assert item.join(1)


def test_service_requests_translation_and_shows_error(manager):
    display, requests = DisplayQueue(), []
    service = ControlService(manager(), display, requests.append)
    service.on_action("translate_now", 1.5)
    service.on_action("other", 2.5)
    assert requests == [1.5]
    manager().register({"a": KEY}, lambda *a: None, lambda key: None)
    service.start(HotkeySettings(translate_now=KEY))
    (message,) = display.drain()
    assert message.kind is StatusKind.HOTKEY_ERROR and message.detail == KEY.text
