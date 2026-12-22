"""평가 · 재번역 요청의 글 (BR-U3-62, 63, 102, 103, 109, PU3-P3, C2, A3).

번역 요청과 똑같은 앞부분 (지시문 · 용어집 · 응답 형식) 뒤에 붙는다. 서버가 앞부분을 다시 읽지 않는다.
"""

from __future__ import annotations

from typing import Callable, Sequence

from screen_translator.handlers.parsing import ParseError, TranslationResult, extract_json_object
from screen_translator.handlers.prompt import TOKEN_LIMIT, estimate_tokens

_NOTHING_ADDED = "Never add anything that is not in the Japanese text."
_KEEP = f"Keep the parts that are already correct. {_NOTHING_ADDED}"
_FORMAT = "in the same JSON format"


def review_task(result: TranslationResult) -> str:
    """번역 1개가 맞는지 묻는다."""
    return (
        "Do not translate now. Instead, review this Korean translation of the dialogue in the image:\n"
        f"Japanese: {result.source}\nKorean: {result.translation}\n"
        "Fail it only for a wrong meaning, missing content, or clearly unnatural Korean. Return only one JSON object: "
        '{"ok": true or false, "reason": "short reason in Korean, or empty"}'
    )


def parse_review(text: str) -> tuple[bool, str]:
    """(통과, 이유). 읽을 수 없으면 ParseError."""
    data = extract_json_object(text)
    if not isinstance(data.get("ok"), bool):
        raise ParseError("평가 응답에 ok 가 없음")
    reason = data.get("reason")
    return data["ok"], reason.strip() if isinstance(reason, str) else ""


def _problems(reasons: Sequence[str]) -> str:
    return "\n".join(["Problems found in it:", *(f"- {reason}" for reason in reasons)])


def fix_task(translation: str, reasons: Sequence[str]) -> str:
    """이전 번역에서 찾은 문제를 고치게 한다 (재번역 루프)."""
    return (
        f"A previous Korean translation of this image was:\n{translation}\n{_problems(reasons)}\n"
        f"Fix them and return a corrected translation {_FORMAT}. {_KEEP}"
    )


def improve_task(translation: str, reasons: Sequence[str]) -> str:
    """수동 재번역의 첫 번째: 틀린 곳만 고친다."""
    found = f"{_problems(reasons)}\n" if reasons else ""
    # 구절마다 대조하게 하지 않으면 바른 번역에도 용어집의 말을 덧붙인다 (NFR-U3-23, 8번 가운데 4번 → 0번)
    same = "" if reasons else " If there is nothing wrong, return it unchanged."
    return (
        f"A previous Korean translation of this image was:\n{translation}\n{found}"
        "The player was not satisfied with it. First read the Japanese text in the image, then check the translation "
        "phrase by phrase: every Korean phrase must come from a Japanese phrase in the image, and every Japanese phrase "
        "must be translated. Fix mistranslations, omissions and unnatural Korean, and return an improved translation "
        f"{_FORMAT}.{same} {_KEEP}"
    )


def reword_task(translations: Sequence[str], reasons: Sequence[str]) -> str:
    """수동 재번역의 두 번째부터: 틀린 곳이 없으면 뜻을 지키면서 다른 표현으로. translations 는 오래된 것부터."""
    listing = "\n".join(f"{number}. {text}" for number, text in enumerate(translations, 1))
    found = f"{_problems(reasons)}\n" if reasons else ""
    return (
        f"Previous Korean translations of this image were:\n{listing}\n{found}"
        "The player was not satisfied with any of them. Compare the last one with the Japanese text in the image, find "
        f"mistranslations, omissions and unnatural Korean, and return an improved translation {_FORMAT}. Fix every "
        "mistake you find. If there is no mistake, reword it: the new translation must differ from all the previous "
        f"ones but keep the same meaning. {_NOTHING_ADDED}"
    )


def fit_reword_task(translations: Sequence[str], reasons: Sequence[str], prefix: str) -> str:
    """한도를 넘으면 오래된 번역부터 뺀다. 가장 최근 번역은 빼지 않는다 (PU3-C2)."""
    make: Callable[[Sequence[str]], str] = lambda kept: reword_task(kept, reasons)
    kept = list(dict.fromkeys(reversed(translations)))[::-1]  # 같은 번역은 마지막 것만
    while len(kept) > 1 and estimate_tokens(f"{prefix}\n{make(kept)}") > TOKEN_LIMIT:
        kept.pop(0)
    return make(kept)
