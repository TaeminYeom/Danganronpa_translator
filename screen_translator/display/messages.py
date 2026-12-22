"""표시 큐: 다른 스레드가 번역 창에 보내는 요청 (BR-U1-59). 창의 구현은 알지 못한다."""

from __future__ import annotations

import queue
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

from screen_translator.pipeline.jobs import ErrorKind, TranslationOutcome


class StatusKind(Enum):
    SEARCHING_WINDOW = "searching"
    PREPARING_MODEL = "preparing"
    SERVER_ERROR = "server_error"
    CAPTURE_ERROR = "capture_error"
    HOTKEY_ERROR = "hotkey_error"
    TRANSLATING = "translating"
    CONFIG_ERROR = "config_error"
    STORAGE_ERROR = "storage_error"


@dataclass(frozen=True)
class StatusUpdate:
    """상태 하나를 켜거나 끈다. 여러 개가 켜져 있을 때 무엇을 보일지는 DisplayBoard 가 정한다."""

    kind: StatusKind
    active: bool = True
    error_kind: ErrorKind | None = None
    detail: str = ""


@dataclass(frozen=True)
class OptionsUpdate:
    """표시 옵션 (DisplayOptions) 가운데 바꿀 항목."""

    changes: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToggleSource:
    """원문 보기를 켜거나 끈다 (BR-U3-07)."""


DisplayMessage = TranslationOutcome | StatusUpdate | OptionsUpdate | ToggleSource


class DisplayQueue:
    def __init__(self) -> None:
        self._queue: queue.SimpleQueue[DisplayMessage] = queue.SimpleQueue()

    def show_outcome(self, outcome: TranslationOutcome) -> None:
        self._queue.put(outcome)

    def show_status(
        self, kind: StatusKind, active: bool = True, *, error_kind: ErrorKind | None = None, detail: str = ""
    ) -> None:
        self._queue.put(StatusUpdate(kind, active, error_kind, detail))

    def update_options(self, **changes: Any) -> None:
        self._queue.put(OptionsUpdate(changes))

    def toggle_source(self) -> None:
        self._queue.put(ToggleSource())

    def drain(self) -> list[DisplayMessage]:
        """쌓인 요청을 모두 꺼낸다 (UI 스레드)."""
        messages = []
        while True:
            try:
                messages.append(self._queue.get_nowait())
            except queue.Empty:
                return messages
