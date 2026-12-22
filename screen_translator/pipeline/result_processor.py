"""번역 결과 처리: 화자 → 불일치 → 후보 → 직전 대사 (기능 설계 흐름 3, PU2-R3).

한 단계에서 오류가 나도 나머지를 계속하고, 예외를 밖으로 내보내지 않는다. 번역 표시가 먼저다 (NFR-U2-31).
"""

from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Callable, TypeVar

from screen_translator.glossary.candidates import Candidate, CandidateCollector
from screen_translator.glossary.glossary import Glossary, Mismatch, shown_speaker
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.translation.context import ContextEntry, ContextMemory

log = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass(frozen=True)
class ProcessedResult:
    result: TranslationResult  # 화자 표기를 바꾼 결과
    mismatches: tuple[Mismatch, ...] = ()
    candidates: tuple[Candidate, ...] = ()


def _guard(step: str, action: Callable[[], T], fallback: T) -> T:
    try:
        return action()
    except Exception as exc:
        # 예외 문구에 대사가 들어 있을 수 있어 종류와 위치만 남긴다 (PU2-SE1)
        last = traceback.extract_tb(exc.__traceback__)[-1]
        log.error(
            "결과 처리 오류 (%s): %s, %s:%s", step, type(exc).__name__, Path(last.filename).name, last.lineno,
            extra={"repeat_key": f"result {step} {type(exc).__name__}"},
        )  # fmt: skip
        return fallback


class ResultProcessor:
    def __init__(self, context: ContextMemory) -> None:
        self._context = context

    def process(
        self,
        result: TranslationResult,
        glossary: Glossary | None,
        *,
        seen_at: datetime,
        dialogue_id: int | None = None,
        partial: bool = False,
    ) -> ProcessedResult:
        """partial: 대사가 나타나는 중에 번역함. 후보와 직전 대사에는 넣지 않는다."""
        if result.is_empty:
            return ProcessedResult(result)
        speaker = _guard("화자", lambda: shown_speaker(glossary, result), result.speaker_translation)
        shown = replace(result, speaker_translation=speaker)
        mismatches = _guard("불일치", lambda: tuple(glossary.check(result)) if glossary else (), ())
        if partial:
            return ProcessedResult(shown, mismatches)
        candidates = _guard("후보", lambda: tuple(CandidateCollector(glossary).extract(result, seen_at)), ())
        entry = ContextEntry(speaker or result.speaker_source, result.source, result.translation, dialogue_id)
        _guard("직전 대사", lambda: self._context.add(entry), None)
        return ProcessedResult(shown, mismatches, candidates)
