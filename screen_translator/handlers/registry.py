"""화면 처리기 인터페이스와 등록부 (C05). 화면 종류가 늘면 처리기를 추가한다."""

from __future__ import annotations

from typing import Protocol, Sequence

from PIL import Image

from screen_translator.glossary.glossary import Glossary
from screen_translator.handlers.image_ops import PreparedImage
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.translation.context import ContextEntry
from screen_translator.translation.model_client import ChatMessage, ModelResponse


class ScreenHandler(Protocol):
    screen_type: str

    def crop(self, image: Image.Image) -> PreparedImage: ...

    def prefix(self, glossary: Glossary | None = None) -> str: ...

    def build_messages(
        self,
        prepared: PreparedImage,
        glossary: Glossary | None = None,
        context: Sequence[ContextEntry] = (),
        *,
        task: str = "",
    ) -> list[ChatMessage]: ...

    def parse(self, response: ModelResponse | str, *, allow_empty: bool = False) -> TranslationResult: ...


class HandlerRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, ScreenHandler] = {}

    def register(self, handler: ScreenHandler, key: str | None = None) -> None:
        """key: 정보 화면은 화면마다 처리기가 달라 `panel:<이름>` 을 쓴다. 없으면 화면 종류."""
        self._handlers[key or handler.screen_type] = handler

    def get(self, key: str) -> ScreenHandler:
        """처리기를 찾는다. 없으면 모르는 화면으로 번역한다 (PU4-R1)."""
        return self._handlers.get(key) or self._handlers.get("unknown") or self._handlers["dialogue"]
