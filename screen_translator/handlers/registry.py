"""화면 처리기 인터페이스와 등록부 (C05). 화면 종류가 늘면 처리기를 추가한다 (U4 · U6)."""

from __future__ import annotations

from typing import Protocol, Sequence

from PIL import Image

from screen_translator.glossary.glossary import Glossary
from screen_translator.handlers.image_ops import PreparedImage
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.handlers.prompt import PromptBuilder
from screen_translator.translation.context import ContextEntry
from screen_translator.translation.model_client import ChatMessage, ModelResponse


class ScreenHandler(Protocol):
    screen_type: str

    def crop(self, image: Image.Image) -> PreparedImage: ...

    prompt: PromptBuilder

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

    def register(self, handler: ScreenHandler) -> None:
        self._handlers[handler.screen_type] = handler

    def get(self, screen_type: str) -> ScreenHandler:
        """처리기를 찾는다. U4 전까지는 어떤 화면이든 대사 처리기로 번역한다 (BR-U1-14, 수동 번역)."""
        return self._handlers.get(screen_type) or self._handlers["dialogue"]
