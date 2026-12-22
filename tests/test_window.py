"""TranslationWindow 시험 (AC-05-2, AC-05-3). 화면에 띄우지 않는 Qt 모드로 그린다."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from screen_translator.display.board import DisplayBoard, DisplayOptions  # noqa: E402
from screen_translator.display.messages import DisplayQueue, StatusKind  # noqa: E402
from screen_translator.display.window import TranslationWindow  # noqa: E402
from screen_translator.display.window_state import WindowState  # noqa: E402
from tests.test_display_board import ok  # noqa: E402

LONG = "아주 긴 대사가 이어집니다. " * 12


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def make(app):
    windows = []

    def build(width=900, height=700, on_close=lambda: None, **options):
        messages = DisplayQueue()
        window = TranslationWindow(DisplayBoard(DisplayOptions(**options)), messages, title="t", on_close=on_close)
        window.resize(width, height)
        window.show()
        app.processEvents()
        windows.append(window)
        return window, messages

    yield build
    for window in windows:
        window.close()


def visible(window):
    """보이는 대사를 위에서 아래 순서로."""
    items = [i for i in window.dialogues.items if i.isVisible()]
    return sorted(items, key=lambda i: i.y())


def test_lines_are_drawn_oldest_on_top_with_latest_emphasized(make):
    window, messages = make()
    for n in range(3):
        messages.show_outcome(ok(f"대사 {n}", n))
    window.poll()
    items = visible(window)
    assert [i.translation.text() for i in items] == ["대사 0", "대사 1", "대사 2"]
    assert items[-1].translation.font().pixelSize() == 32 and items[-1].translation.font().bold()
    assert items[0].translation.font().pixelSize() == 22 and not items[0].translation.font().bold()
    assert items[-1].geometry().bottom() <= window.dialogues.height()
    assert not items[0].source.isVisible()


def test_small_window_hides_old_lines_but_shows_all_of_latest(make):
    window, messages = make(width=500, height=420)
    for n in range(4):
        messages.show_outcome(ok(f"{n} {LONG}", n))
    window.poll()
    items = visible(window)
    assert len(items) < 4 and items[-1].translation.text().startswith("3 ")
    for size in ((500, 420), (300, 240), (1200, 900)):
        window.resize(*size)
        QApplication.processEvents()
        latest = visible(window)[-1]
        assert latest.y() >= 0 and latest.geometry().bottom() <= window.dialogues.height()
        assert latest.height_for(latest.width()) <= latest.height()  # 잘리지 않음


def test_source_and_missing_speaker(make):
    window, messages = make(show_source=True)
    messages.show_outcome(ok("번역", 1, source="原文", speaker=("", "")))
    window.poll()
    item = visible(window)[0]
    assert item.source.isVisible() and item.source.text() == "原文"
    assert item.speaker.isVisible() and item.speaker.text() == "(화자 미확인)"


def test_markup_in_text_is_shown_as_is(make):
    window, messages = make()
    messages.show_outcome(ok("<b>굵게</b>", 1))
    window.poll()
    assert visible(window)[0].translation.textFormat() == Qt.TextFormat.PlainText


def test_status_and_external_server(make):
    window, messages = make(external_server=True)
    messages.show_status(StatusKind.SEARCHING_WINDOW)
    window.poll()
    assert window.findChild(QLabel, "status-text").text() == "게임 창을 찾는 중"
    assert window.findChild(QLabel, "external-server-text").isVisible()
    plain, _ = make()
    assert not plain.findChild(QLabel, "external-server-text").isVisible()


def test_does_not_take_focus_and_stays_on_top(make):
    window, _ = make()
    assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    other, _ = make(always_on_top=False)
    assert not other.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


def test_place_and_state_round_trip(make):
    window, _ = make()
    window.place(WindowState(50, 60, 500, 300))
    assert window.current_state() == WindowState(50, 60, 500, 300)
    window.showMinimized()
    assert window.current_state() == WindowState(50, 60, 500, 300)


def test_close_notifies_once(make):
    calls = []
    window, _ = make(on_close=lambda: calls.append(1))
    window.close()
    window.close()
    assert calls == [1]


def test_bad_message_does_not_stop_the_rest(make, caplog):
    window, messages = make()
    messages._queue.put(object())
    messages.show_outcome(ok("다음", 1))
    window.poll()
    assert [i.translation.text() for i in visible(window)] == ["다음"] and "표시 중 오류" in caplog.text
