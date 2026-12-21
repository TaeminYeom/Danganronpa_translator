"""시험용 가짜: FakeModelClient, FakeOllamaInfo (NFR-U0-22)."""

from __future__ import annotations

from typing import Callable, Sequence

from screen_translator.translation.model_client import ChatMessage, GenerationOptions, ModelResponse
from tools.bench.ollama_info import LoadedModel, ServerUnreachable

GOOD_TEXT = '{"speaker_source": "ウサミ", "speaker_translation": "우사미", "source": "はい", "translation": "네"}'


def ok_response(text: str = GOOD_TEXT, elapsed_s: float = 1.0) -> ModelResponse:
    return ModelResponse(
        text=text,
        reasoning_chars=0,
        elapsed_s=elapsed_s,
        first_token_s=elapsed_s / 2,
        input_tokens=2127,
        cached_tokens=0,
        output_tokens=73,
        finish_reason="stop",
    )


class FakeModelClient:
    """미리 정한 응답 · 예외를 차례로 돌려주고 받은 요청을 기록한다."""

    def __init__(
        self, script: Sequence[ModelResponse | BaseException] | Callable[[int], ModelResponse | BaseException]
    ):
        self._script = script
        self.calls: list[tuple[list[ChatMessage], GenerationOptions, float | None]] = []

    def chat(self, messages, options, *, timeout_s=None) -> ModelResponse:
        index = len(self.calls)
        self.calls.append((list(messages), options, timeout_s))
        item = self._script(index) if callable(self._script) else self._script[index]
        if isinstance(item, BaseException):
            raise item
        return item


class FakeOllamaInfo:
    def __init__(
        self,
        *,
        alive: bool = True,
        loaded: Sequence[LoadedModel] = (),
        alive_after_failures: bool = True,
    ) -> None:
        self.alive = alive
        self.loaded = list(loaded)
        self.alive_after_failures = alive_after_failures
        self.alive_checks = 0
        self.unloaded: list[str] = []
        self.stuck: set[str] = set()  # unload 해도 내려가지 않는 모델

    def version(self) -> str:
        if not self.alive:
            raise ServerUnreachable("down")
        return "0.40.25"

    def is_alive(self) -> bool:
        self.alive_checks += 1
        return self.alive_after_failures

    def loaded_models(self) -> list[LoadedModel]:
        if not self.alive:
            raise ServerUnreachable("down")
        return list(self.loaded)

    def model_digest(self, name: str) -> str | None:
        return "sha256:fake"

    def unload(self, name: str) -> bool:
        self.unloaded.append(name)
        if name in self.stuck:
            return False
        self.loaded = [m for m in self.loaded if m.name != name]
        return True
