"""C10 CandidateCollector: 용어집에 없는 고유명사 후보 뽑기 (BR-U2-50 ~ 58).

후보를 용어집에 넣지 않는다 (AC-14-3). 이미 저장된 후보와의 중복은 저장할 때 뺀다 (U3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from screen_translator.glossary.glossary import Glossary
from screen_translator.glossary.text import compact, has_letters
from screen_translator.handlers.parsing import TranslationResult

_SOURCE_MARKS = {"『": "』", "“": "”"}
_TRANSLATION_MARKS = {**_SOURCE_MARKS, '"': '"', "‘": "’", "'": "'"}
_SENTENCE_END = re.compile(r"[。!?]")  # 비교용 글자로 바꾼 뒤에 찾음 (！ → !)


class CandidateKind(Enum):
    SPEAKER = "speaker"
    EMPHASIS = "emphasis"


@dataclass(frozen=True)
class Candidate:
    source: str
    translation: str  # 짝을 찾지 못하면 빈 값
    kind: CandidateKind
    first_seen: datetime
    sentence: tuple[str, str] | None = None  # 짝을 찾지 못했을 때의 대사 (원문, 번역)


def _emphasized(text: str, marks: dict[str, str]) -> list[str]:
    """강조된 말. 겹쳐 있으면 바깥쪽 하나만."""
    found, index = [], 0
    while index < len(text):
        close = marks.get(text[index])
        end = text.find(close, index + 1) if close else -1
        if end == -1:
            index += 1
            continue
        found.append(text[index + 1 : end])
        index = end + 1
    return found


class CandidateCollector:
    def __init__(self, glossary: Glossary | None) -> None:
        self._glossary = glossary

    def _is_new(self, word: str) -> bool:
        return has_letters(word) and not (self._glossary and self._glossary.contains(word))

    def extract(self, result: TranslationResult, seen_at: datetime) -> list[Candidate]:
        """대사 1개의 후보. 같은 말은 한 번만."""
        sentence = (result.source, result.translation)
        pairs = [(CandidateKind.SPEAKER, result.speaker_source, result.speaker_translation)]
        words = _emphasized(result.source, _SOURCE_MARKS)
        translated = _emphasized(result.translation, _TRANSLATION_MARKS)
        if len(words) != len(translated):
            translated = [""] * len(words)
        for word, translation in zip(words, translated):
            if not _SENTENCE_END.search(compact(word)):  # 말이 아니라 인용한 문장 (BR-U2-53)
                source = "".join(line.strip() for line in word.splitlines())
                pairs.append((CandidateKind.EMPHASIS, source, " ".join(translation.split())))
        found: dict[str, Candidate] = {}
        for kind, source, translation in pairs:
            if self._is_new(source):
                candidate = Candidate(source, translation, kind, seen_at, None if translation else sentence)
                found.setdefault(compact(source), candidate)
        return list(found.values())
