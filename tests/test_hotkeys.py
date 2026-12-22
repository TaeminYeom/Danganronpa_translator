"""단축키 시험 (AC-13-1, BR-U1-35, 65). 실제 Windows 등록을 쓰되, 아무도 쓰지 않을 키로 한다."""

from __future__ import annotations

import threading
from dataclasses import replace

import pytest

from screen_translator.config.models import HotkeySettings, parse_hotkey
from screen_translator.control import hotkeys
from screen_translator.control.hotkeys import HotkeyManager, HotkeyTable
from screen_translator.control.service import ControlService
from screen_translator.display.messages import DisplayQueue, OptionsUpdate, StatusKind, ToggleSource
from screen_translator.pipeline.last_dialogue import LastDialogueHolder

KEY = parse_hotkey("Ctrl+Alt+Shift+F23")
UNUSED = [parse_hotkey(f"Ctrl+Alt+Shift+F{n}") for n in (13, 14, 15, 16)]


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


class FakeStage:
    def __init__(self):
        self.calls = []

    def request_manual(self, pressed_at):
        self.calls.append(("manual", pressed_at))

    def request_improve(self, pressed_at, target):
        self.calls.append(("improve", pressed_at, target))

    def set_auto(self, enabled):
        self.calls.append(("auto", enabled))


def test_service_actions(manager):
    display, stage, last = DisplayQueue(), FakeStage(), LastDialogueHolder()
    service = ControlService(manager(), display, stage, last, auto=False)
    service.on_action("translate_now", 1.5)
    service.on_action("improve", 2.0)
    last.current = "대사"
    service.on_action("improve", 2.5)
    last.current = "나중 대사"  # 누른 순간의 대사가 붙어 있어야 함
    service.on_action("other", 3.0)
    assert stage.calls == [("manual", 1.5), ("improve", 2.0, None), ("improve", 2.5, "대사")]
    assert display.drain() == []

    stage.calls.clear()
    for _ in range(2):
        service.on_action("toggle_auto", 4.0)
    service.on_action("toggle_source", 5.0)
    service.set_auto(True)
    assert stage.calls == [("auto", True), ("auto", False), ("auto", True)]
    assert display.drain() == [
        OptionsUpdate({"auto_enabled": True}), OptionsUpdate({"auto_enabled": False}), ToggleSource(),
        OptionsUpdate({"auto_enabled": True}),
    ]  # fmt: skip


def test_service_shows_registration_errors_and_keeps_the_old_key(manager):
    display = DisplayQueue()
    service = ControlService(manager(), display, FakeStage(), LastDialogueHolder())
    names = ("toggle_auto", "translate_now", "improve", "toggle_source")
    settings = HotkeySettings(**dict(zip(names, UNUSED)))
    service.start(settings)
    (message,) = display.drain()
    assert message.kind is StatusKind.HOTKEY_ERROR and not message.active

    manager().register({"a": KEY}, lambda *a: None, lambda key: None)  # 다른 프로그램이 쓰는 키
    service.change_hotkeys(replace(settings, improve=KEY))
    error, labels = display.drain()
    assert error.active and error.detail == KEY.text
    assert labels.changes["improve_hotkey"] == UNUSED[2].text and labels.changes["hotkey"] == UNUSED[1].text
    service.change_hotkeys(settings)
    assert not display.drain()[0].active


class FakeRegistry:
    """다른 프로그램이 쓰는 키 (taken) 는 등록되지 않는 가짜 등록 함수."""

    def __init__(self, *taken):
        self.taken = {(k.modifiers, k.vk) for k in taken}
        self.active, self.log = {}, []

    def register(self, number, key):
        value = (key.modifiers, key.vk)
        if value in self.taken or value in self.active.values():
            return False
        self.active[number] = value
        self.log.append(f"+{key.text}")
        return True

    def unregister(self, number):
        del self.active[number]
        self.log.append(f"-{number}")


def table(*taken):
    registry = FakeRegistry(*taken)
    return HotkeyTable(registry.register, registry.unregister), registry


F7, F8, F9, F10 = (parse_hotkey(f"F{n}") for n in (7, 8, 9, 10))


def test_only_changed_actions_are_registered_again():
    made, registry = table()
    assert made.apply({"a": F8, "b": F9}) == []
    registry.log.clear()
    assert made.apply({"a": F8, "b": F10}) == [] and registry.log == ["-2", "+F10"]
    assert (made.action(1), made.action(2), made.action(3)) == ("a", "b", None)


def test_swapping_keys_works_and_failures_fall_back():
    made, _ = table(F7)
    made.apply({"a": F8, "b": F9})
    assert made.apply({"a": F9, "b": F8}) == [] and made.keys == {"a": F9, "b": F8}
    assert made.apply({"a": F7, "b": F10}) == [F7] and made.keys == {"a": F9, "b": F10}
    assert made.apply({"a": F9, "b": F10}) == []


def test_key_missing_at_start_is_retried():
    made, registry = table(F8)
    assert made.apply({"a": F8}) == [F8] and made.keys == {} and made.action(1) is None
    registry.taken.clear()
    assert made.apply({"a": F8}) == [] and made.keys == {"a": F8}
