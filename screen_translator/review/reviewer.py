"""C09 QualityReviewer: 번역 1개가 괜찮은지 본다. 규칙 → 모델 순서 (BR-U3-61, 62, 66, PU3-R6)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Callable

from screen_translator.glossary.glossary import Glossary
from screen_translator.glossary.text import compact, has_letters
from screen_translator.handlers.parsing import ParseError, TranslationResult
from screen_translator.review.prompts import parse_review, review_task
from screen_translator.translation.model_client import ModelError, ModelGenerationError

log = logging.getLogger(__name__)

# 가나 · 한자. 가운뎃점 (・) 과 장음 부호 (ー) 는 한국어 글에도 쓰일 수 있어 뺀다
_JAPANESE = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff6f\uff71-\uff9d]")
MIN_LENGTH_RATIO = 0.5
MIN_LENGTH_SOURCE = 8  # 이보다 짧은 원문은 길이로 판단하지 않는다 (NFR-U3-21)

RULE, MODEL = "rule", "model"


@dataclass(frozen=True)
class ReviewVerdict:
    passed: bool
    reasons: tuple[str, ...] = ()
    checked_by: str = RULE
    server_failed: bool = False  # 평가 요청이 서버 오류로 실패함. 번역은 통과로 본다


def check_rules(result: TranslationResult, glossary: Glossary | None) -> tuple[str, ...]:
    """규칙으로 찾은 문제. 글자 없이 기호만 있는 대사는 검사하지 않는다."""
    if not has_letters(result.source):
        return ()
    source, translation = compact(result.source), compact(result.translation)
    reasons = [
        f"용어집 표기와 다름: {m.source} = {m.expected}" for m in (glossary.check(result) if glossary else ())
    ]
    if left := "".join(dict.fromkeys(_JAPANESE.findall(result.translation))):
        reasons.append(f"번역문에 일본어가 남음: {left}")
    if source == translation:
        reasons.append("번역이 원문과 같음")
    if len(source) >= MIN_LENGTH_SOURCE and len(translation) < len(source) * MIN_LENGTH_RATIO:
        reasons.append("번역이 원문의 절반보다 짧음 (빠진 내용이 있음)")
    return tuple(reasons)


def review(
    result: TranslationResult, glossary: Glossary | None, ask: Callable[[str], str]
) -> ReviewVerdict:
    """ask: 평가 요청의 글을 받아 같은 화면으로 모델에 보내고 응답을 돌려주는 함수."""
    if not has_letters(result.source):
        return ReviewVerdict(True)
    if reasons := check_rules(result, glossary):
        return ReviewVerdict(False, reasons)
    try:
        passed, reason = parse_review(ask(review_task(result)))
    except (ParseError, ModelError) as exc:
        # 평가할 수 없으면 통과로 본다. 번역을 막지 않는다
        log.warning("번역 평가 실패: %s", exc, extra={"repeat_key": f"review {type(exc).__name__}"})
        server = isinstance(exc, ModelError) and not isinstance(exc, ModelGenerationError)
        return ReviewVerdict(True, checked_by=MODEL, server_failed=server)
    return ReviewVerdict(passed, () if passed else (reason or "모델이 틀렸다고 봄 (이유 없음)",), MODEL)
