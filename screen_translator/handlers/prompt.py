"""요청 글 구성과 길이 한도 (BR-U2-10 ~ 19, PU2-P1, C1 ~ C3, R2).

순서: 지시문 → 용어집 → 말투 → 응답 형식 → 직전 대사 → (평가 · 재번역의 할 일, U3) → (이미지). 앞의 네 부분은 요청마다 글자까지 같아야
서버가 앞부분을 다시 계산하지 않는다.
"""

from __future__ import annotations

import logging
import math
from typing import Sequence

from screen_translator.glossary.glossary import Glossary
from screen_translator.translation.context import ContextEntry

log = logging.getLogger(__name__)

# 글 (이미지 제외) 의 한도. 문맥 한도 8,192 에 가까워지면 Ollama 는 오류 없이 글 전체를 버린다
TOKEN_LIMIT = 6500
# 이보다 짧은 요청은 버려진 것과 이미지 토큰을 구분할 수 없어 확인하지 않는다
DROP_CHECK_MIN = 500

_GLOSSARY = (
    "Glossary (Japanese = Korean). When one of these appears in the image, use exactly this Korean spelling in the "
    "translation. Do not add glossary words that are not in the image:"
)
_SPEECH = "Speech styles. Apply a style only when that person is the speaker:"
_CONTEXT = "Previous dialogue lines, only for understanding the flow. Do not repeat or translate them:"


def estimate_tokens(text: str) -> int:
    """글자 수로 어림한 토큰 수. 실제 (gemma4) 보다 조금 크게 나온다."""
    ascii_count = sum(c.isascii() for c in text)
    return math.ceil(ascii_count / 3 + len(text) - ascii_count)


def text_was_dropped(text: str, input_tokens: int | None) -> bool:
    """서버가 요청 글을 버리고 이미지만 읽었는가. input_tokens 는 서버가 알려 준 입력 토큰."""
    expected = estimate_tokens(text)
    return input_tokens is not None and expected >= DROP_CHECK_MIN and input_tokens < expected / 2


def _context_line(entry: ContextEntry) -> str:
    speaker = f"{entry.speaker}: " if entry.speaker else ""
    return " ".join(f"{speaker}{entry.source} -> {entry.translation}".split())


class PromptBuilder:
    def __init__(self, instruction: str, response_format: str) -> None:
        self._instruction = instruction.strip()
        self._format = response_format
        self._cached: tuple[Glossary | None, str] | None = None

    def prefix(self, glossary: Glossary | None = None) -> str:
        """직전 대사 앞까지의 글. 용어집 객체가 같으면 만들어 둔 글을 그대로 쓴다."""
        if self._cached is None or self._cached[0] is not glossary:
            self._cached = (glossary, self._make_prefix(glossary))
        return self._cached[1]

    def _make_prefix(self, glossary: Glossary | None) -> str:
        parts = [self._instruction]
        if glossary is not None and glossary.forms():
            parts += [_GLOSSARY, *(f"{source} = {target}" for source, target in glossary.forms())]
            styles = [f"{(e.speaker or (e.source,))[0]}: {e.speech}" for e in glossary.entries() if e.speech]
            if styles:
                parts += [_SPEECH, *styles]
        return "\n".join([*parts, self._format])

    def build(
        self, glossary: Glossary | None = None, context: Sequence[ContextEntry] = (), task: str = ""
    ) -> str:
        """요청 글. 한도를 넘으면 오래된 직전 대사부터 뺀다 (BR-U2-18).

        task: 번역 대신 할 일 (평가 · 재번역). 앞부분은 번역 요청과 글자까지 같다 (PU3-P3).
        """
        prefix = self.prefix(glossary)
        tail = [task] if task else []
        lines = [_context_line(entry) for entry in context]
        while lines:
            text = "\n".join([prefix, _CONTEXT, *lines, *tail])
            if estimate_tokens(text) <= TOKEN_LIMIT:
                break
            lines.pop(0)
        dropped = len(context) - len(lines)
        if dropped:
            log.info("요청이 길어 직전 대사 %d개를 뺌", dropped, extra={"repeat_key": "context trimmed"})
        return text if lines else "\n".join([prefix, *tail])

    def too_long(self, glossary: Glossary) -> str | None:
        """용어집만으로 한도를 넘으면 사용자에게 보일 안내 (BR-U2-18, PU2-C3)."""
        size = estimate_tokens(self.prefix(glossary))
        if size <= TOKEN_LIMIT:
            return None
        per_entry = (size - estimate_tokens(self.prefix(None))) / max(len(glossary), 1)
        count = min(math.ceil((size - TOKEN_LIMIT) / per_entry), len(glossary)) if per_entry > 0 else 0
        return (
            f"용어집이 너무 깁니다 (토큰 어림값 {size:,}, 한도 {TOKEN_LIMIT:,}). "
            f"항목을 약 {count}개 줄여 주세요 (지금 {len(glossary)}개)"
        )
