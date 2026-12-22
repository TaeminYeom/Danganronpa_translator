"""C12 TranslationWindow: 옆 모니터에 띄우는 번역 창 (PySide6). 무엇을 보일지는 DisplayBoard 가 정한다."""

from __future__ import annotations

import logging
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFont, QGuiApplication, QResizeEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from screen_translator.display.board import DisplayBoard, DisplayLine, DisplayOptions
from screen_translator.display.messages import DisplayQueue
from screen_translator.display.window_state import WindowState, place_window

log = logging.getLogger(__name__)

POLL_MS = 50
FONT_FAMILY = "Malgun Gothic"
MIN_FONT_SIZE = 8
OLD_LINE_RATIO = 0.7

BACKGROUND = "#16181d"
COLOR_LATEST = "#f4f4f2"
COLOR_OLD = "#8d929c"
COLOR_SPEAKER = "#f2b84b"
COLOR_ERROR = "#ff7b72"


def _label(name: str, parent: QWidget) -> QLabel:
    label = QLabel(parent)
    label.setObjectName(name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _style(label: QLabel, size: float, color: str, bold: bool = False) -> None:
    font = QFont(FONT_FAMILY)
    font.setPixelSize(max(MIN_FONT_SIZE, round(size)))
    font.setBold(bold)
    label.setFont(font)
    label.setStyleSheet(f"color: {color};")


class DialogueItem(QWidget):
    """대사 1줄: 화자, 번역, (설정하면) 원문."""

    def __init__(self, index: int, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName(f"dialogue-item-{index}")
        self.speaker = _label("speaker-label", self)
        self.translation = _label("translation-text", self)
        self.source = _label("source-text", self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        for label in (self.speaker, self.translation, self.source):
            layout.addWidget(label)

    def set_line(self, line: DisplayLine, *, latest: bool, size: float, show_source: bool) -> None:
        color = COLOR_ERROR if line.failed else COLOR_LATEST if latest else COLOR_OLD
        self.speaker.setText(line.speaker_text)
        self.translation.setText(line.translation)
        self.source.setText(line.source)
        self.speaker.setVisible(bool(line.speaker_text))
        self.source.setVisible(show_source and bool(line.source))
        named = latest and bool(line.speaker)  # "(화자 미확인)" 은 이름처럼 보이지 않게 흐리게
        _style(self.speaker, size * 0.75, COLOR_SPEAKER if named else COLOR_OLD, named)
        _style(self.translation, size, color, latest)
        _style(self.source, size * 0.65, COLOR_OLD)

    def height_for(self, width: int) -> int:
        layout = self.layout()
        layout.invalidate()
        return layout.totalHeightForWidth(width)


class DialogueList(QWidget):
    """최신 대사를 맨 아래에 두고, 자리가 모자라면 오래된 것부터 숨긴다."""

    SPACING = 14

    def __init__(self, options: DisplayOptions, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("dialogue-list")
        self._options = options
        self._lines: list[DisplayLine] = []
        self.items: list[DialogueItem] = []
        self.set_options(options)

    def set_options(self, options: DisplayOptions) -> None:
        """줄 수 · 글자 크기 · 원문 보기를 바꾼다. 다시 그리는 것은 set_lines 가 한다."""
        self._options = options
        while len(self.items) > options.lines:
            item = self.items.pop()
            item.hide()
            item.deleteLater()
        while len(self.items) < options.lines:
            item = DialogueItem(len(self.items), self)
            item.hide()
            self.items.append(item)

    def set_lines(self, lines: list[DisplayLine]) -> None:
        self._lines = list(lines)
        self._arrange()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self) -> None:
        width, bottom = self.width(), self.height()
        newest_first = list(reversed(self._lines))
        full = False
        for index, item in enumerate(self.items):
            if full or index >= len(newest_first):
                item.hide()
                continue
            latest = index == 0
            size = float(self._options.font_size if latest else self._options.font_size * OLD_LINE_RATIO)
            height = self._fill(item, newest_first[index], latest, size, width)
            while latest and height > bottom and size > MIN_FONT_SIZE:
                # 최신 대사는 항상 전부 보인다. 창이 아주 작으면 글자를 줄인다
                size = max(MIN_FONT_SIZE, size * 0.9)
                height = self._fill(item, newest_first[index], latest, size, width)
            if height > bottom and not latest:
                item.hide()
                full = True
                continue
            item.setGeometry(0, max(0, bottom - height), width, min(height, bottom))
            item.show()
            bottom -= height + self.SPACING

    def _fill(self, item: DialogueItem, line: DisplayLine, latest: bool, size: float, width: int) -> int:
        item.set_line(line, latest=latest, size=size, show_source=self._options.show_source)
        return item.height_for(width)


class TranslationWindow(QWidget):
    def __init__(
        self,
        board: DisplayBoard,
        messages: DisplayQueue,
        *,
        title: str,
        on_close: Callable[[], None] = lambda: None,
    ) -> None:
        super().__init__()
        self._board = board
        self._messages = messages
        self._on_close = on_close
        self._closed = False
        self.setObjectName("translation-window")
        self.setWindowTitle(title)
        # 뜰 때 게임의 포커스를 빼앗지 않는다 (BR-U1-58)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, board.options.always_on_top)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(f"#translation-window {{ background: {BACKGROUND}; }}")

        self.dialogues = DialogueList(board.options, self)
        self.status = _label("status-text", self)
        self.external = _label("external-server-text", self)
        self.external.setWordWrap(False)
        _style(self.external, 16, COLOR_SPEAKER, True)
        self.auto = _label("auto-text", self)
        self.auto.setWordWrap(False)
        self._shown: DisplayOptions | None = None

        bar = QHBoxLayout()
        bar.addWidget(self.status, 1)
        bar.addWidget(self.external)
        bar.addWidget(self.auto)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(12)
        layout.addWidget(self.dialogues, 1)
        layout.addLayout(bar)
        self.setMinimumSize(240, 120)

        self.refresh()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)
        self._timer.start(POLL_MS)

    # ------------------------------------------------------------------ 내용

    def poll(self) -> None:
        """표시 큐를 비운다. 하나가 잘못돼도 나머지는 표시한다 (PU1-R5)."""
        messages = self._messages.drain()
        for message in messages:
            try:
                self._board.apply(message)
            except Exception:
                log.exception("표시 중 오류", extra={"repeat_key": "display"})
        if messages:
            self.refresh()

    def _show_options(self) -> None:
        """바뀐 표시 옵션을 적용한다. 창의 위치와 게임의 포커스는 그대로다 (BR-U1-58)."""
        old, new = self._shown, self._board.options
        if new == old:
            return
        self._shown = new
        self.dialogues.set_options(new)
        self.external.setText(self._board.external_text)
        self.external.setVisible(bool(self._board.external_text))
        self.auto.setText(self._board.auto_text)
        _style(self.auto, 16, COLOR_LATEST if new.auto_enabled else COLOR_OLD)
        if old is not None and new.always_on_top != old.always_on_top:
            visible, area = self.isVisible(), self.geometry()
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, new.always_on_top)  # 이 호출이 창을 숨긴다
            self.setGeometry(area)
            if visible:
                self.show()  # WA_ShowWithoutActivating 이라 포커스를 가져가지 않는다

    def refresh(self) -> None:
        self._show_options()
        self._show_status()
        self.dialogues.set_lines(self._board.lines)

    def _show_status(self) -> None:
        status = self._board.status
        _style(self.status, 16, COLOR_ERROR if status.is_error else COLOR_OLD)
        text = status.text
        if status.short:
            # 좁은 창에서 안내가 여러 줄로 접혀 대사 자리를 빼앗지 않게 한다
            others = sum(label.sizeHint().width() + 12 for label in (self.external, self.auto) if label.text())
            if self.status.fontMetrics().horizontalAdvance(text) > self.width() - 48 - others:
                text = status.short
        self.status.setText(text)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._show_status()

    # ------------------------------------------------------------ 위치 · 종료

    def place(self, saved: WindowState | None) -> None:
        primary = QGuiApplication.primaryScreen()
        screens = sorted(QGuiApplication.screens(), key=lambda s: s is not primary)
        areas = [s.availableGeometry() for s in screens]
        state = place_window(saved, [WindowState(a.x(), a.y(), a.width(), a.height()) for a in areas])
        self.setGeometry(state.x, state.y, state.width, state.height)

    def current_state(self) -> WindowState:
        # 최소화 · 최대화한 채로 닫아도 보통 크기를 저장한다
        area = self.normalGeometry() if self.isMinimized() or self.isMaximized() else self.geometry()
        return WindowState(area.x(), area.y(), area.width(), area.height())

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._closed:
            self._closed = True
            self._timer.stop()
            self._on_close()
        event.accept()
