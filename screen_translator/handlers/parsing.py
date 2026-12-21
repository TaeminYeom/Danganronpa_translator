"""모델 응답 해석 (ResponseParser).

설계 근거: BR-U0-09 ~ 13, NFR-U0-08.
- 코드 블록 표시와 앞뒤 설명 글을 걷어 내고 첫 번째 완결된 JSON 객체를 읽는다 (BR-U0-10)
- `source`, `translation` 은 필수, 공백을 뺀 뒤 비면 안 됨 (BR-U0-11)
- 화자 항목은 없거나 비어도 됨 (BR-U0-12)
- 값은 문자열, 앞뒤 공백 제거, 그 밖의 항목 무시 (BR-U0-13)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Iterator

REQUIRED_FIELDS = ("source", "translation")
OPTIONAL_FIELDS = ("speaker_source", "speaker_translation")

_FENCE = re.compile(r"```[A-Za-z0-9_-]*")


class ParseError(ValueError):
    """응답이 결과 형식에 맞지 않음 (형식 오류)."""


@dataclass(frozen=True)
class TranslationResult:
    speaker_source: str
    speaker_translation: str
    source: str
    translation: str


def _balanced_objects(text: str) -> Iterator[str]:
    """글 안의 `{ ... }` 균형 덩어리를 앞에서부터 돌려준다 (문자열 안의 괄호는 무시)."""
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        end = -1
        for i in range(start, len(text)):
            ch = text[i]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end == -1:
            return
        yield text[start : end + 1]
        start = text.find("{", start + 1)


def extract_json_object(text: str) -> dict:
    """코드 블록 표시 · 설명 글을 걷어 내고 첫 번째 완결된 JSON 객체를 돌려준다."""
    cleaned = _FENCE.sub("", text or "")
    for candidate in _balanced_objects(cleaned):
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise ParseError("응답에서 JSON 객체를 찾지 못함")


def parse_translation(text: str) -> TranslationResult:
    data = extract_json_object(text)
    values: dict[str, str] = {}
    for name in REQUIRED_FIELDS + OPTIONAL_FIELDS:
        raw = data.get(name)
        if raw is None:
            if name in REQUIRED_FIELDS:
                raise ParseError(f"필수 항목 없음: {name}")
            raw = ""
        if not isinstance(raw, str):
            raise ParseError(f"항목 {name} 이 문자열이 아님")
        value = raw.strip()
        if name in REQUIRED_FIELDS and not value:
            raise ParseError(f"필수 항목이 비어 있음: {name}")
        values[name] = value
    return TranslationResult(**values)
