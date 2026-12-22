"""저장하는 자료형 (U3 domain-entities.md 1 ~ 3장).

서버 주소 · API 키 · 오류 문구를 넣을 칸을 두지 않는다 (PU3-SE1).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from screen_translator.glossary.candidates import Candidate
from screen_translator.glossary.glossary import Glossary, Mismatch
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.recognition.shape import DialogueShape

AUTO, MANUAL, IMPROVE = "auto", "manual", "improve"
TRIGGER_NAMES = {AUTO: "자동", MANUAL: "수동", IMPROVE: "수동 재번역"}
DIALOGUE = "dialogue"
SCREEN_NAMES = {DIALOGUE: "대사", "menu": "메뉴", "item": "아이템", "evidence": "증거품", "unknown": "모르는 화면"}
OK = "ok"  # LogRecord.status. 실패면 오류 종류의 이름
WITHIN_S = 3.0  # 응답 시간 목표 (NFR-01)


@dataclass(frozen=True)
class LogRecord:
    """끝난 번역 1건."""

    finished_at: datetime
    profile: str
    trigger: str
    status: str
    elapsed_s: float
    model: str
    external: bool
    screen_type: str = DIALOGUE
    speaker_source: str = ""
    speaker: str = ""  # 표시한 화자
    source: str = ""
    translation: str = ""
    from_cache: bool = False
    partial: bool = False
    waited_recovery: bool = False
    retry_count: int = 0
    review_reasons: tuple[str, ...] = ()
    mismatches: tuple[Mismatch, ...] = ()


@dataclass(frozen=True)
class TranslationBasis:
    """번역을 만든 조건. 지금과 다르면 새로 번역한다 (BR-U3-21)."""

    model: str
    request_id: str  # 지시문 · 번역 영역 · 축소 비율이 같은지 확인하는 값
    terms: tuple[tuple[str, str], ...] = ()  # 원문에 나온 용어집의 원어 → 표기
    speech: str = ""  # 화자의 말투 설명


def basis_of(result: TranslationResult, glossary: Glossary | None, model: str, request_id: str) -> TranslationBasis:
    if glossary is None:
        return TranslationBasis(model, request_id)
    terms = tuple(sorted(glossary.terms_in(result.source)))
    return TranslationBasis(model, request_id, terms, glossary.speech_of(result.speaker_source))


@dataclass(frozen=True, eq=False)
class CacheEntry:
    """저장된 번역 1개. result 의 화자는 용어집을 적용하기 전 값이다."""

    shape: DialogueShape
    result: TranslationResult
    basis: TranslationBasis


@dataclass(frozen=True, eq=False)
class SaveRequest:
    """번역 1건에서 저장할 것. 한 번에 모두 저장되거나 모두 저장되지 않는다 (PU3-R1)."""

    record: LogRecord
    cache: CacheEntry | None = None
    candidates: tuple[Candidate, ...] = ()


@dataclass(frozen=True)
class LatencyStats:
    """응답 시간 요약. 뺀 것: 저장된 번역, 서버를 기다린 것, 실패."""

    count: int
    within: int
    median_s: float
    max_s: float
    cached: int
    waited: int
    failed: int

    @property
    def ratio(self) -> float:
        return self.within / self.count if self.count else 0.0
