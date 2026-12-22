"""비교용 글자 만들기 (BR-U2-07). 표시하는 글자는 바꾸지 않는다."""

from __future__ import annotations

import unicodedata


def compact(text: str) -> str:
    """전각 · 반각 차이, 띄어쓰기, 줄바꿈을 없앤 글."""
    return "".join(unicodedata.normalize("NFKC", text).split())


def has_letters(text: str) -> bool:
    """글자 · 숫자가 하나라도 있는가. `???` 나 `……` 는 아니다."""
    return any(c.isalnum() for c in text)
