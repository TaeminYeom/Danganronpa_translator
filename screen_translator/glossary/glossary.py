"""C06 Glossary: 화자 이름 변환과 표기 불일치 검사 (BR-U2-20 ~ 35).

용어집은 읽은 뒤 바뀌지 않는다. 다시 읽을 때는 새 객체로 바꾼다 (PU2-P3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Iterable, Mapping

from screen_translator.glossary.text import compact, has_letters
from screen_translator.handlers.parsing import TranslationResult

PERSON, PLACE, TERM = "person", "place", "term"
CATEGORIES = (PERSON, PLACE, TERM)
_KATAKANA = "[ァ-ヺー]"


@dataclass(frozen=True)
class GlossaryEntry:
    """용어집 항목 1개 (domain-entities.md 1장). evidence · note 는 사람이 보는 값."""

    category: str
    source: str
    target: str
    speaker: tuple[str, ...] = ()
    short_forms: Mapping[str, str] = field(default_factory=dict)
    speech: str = ""
    evidence: tuple[str, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "short_forms", MappingProxyType(dict(self.short_forms)))

    def forms(self) -> list[tuple[str, str]]:
        """이 항목의 원어 → 표기 짝 (대사 표기, 성 · 이름, 화자 표기)."""
        return [(self.source, self.target), *self.short_forms.items(), *((s, self.target) for s in self.speaker)]


def _pattern(word: str) -> re.Pattern[str]:
    """글에서 이 말을 찾는 식. 두 글자 가타카나는 더 긴 가타카나 낱말의 일부면 찾지 않는다 (BR-U2-32)."""
    exact = re.escape(word)
    if len(word) == 2 and re.fullmatch(_KATAKANA * 2, word):
        exact = f"(?<!{_KATAKANA}){exact}(?!{_KATAKANA})"
    return re.compile(exact)


@dataclass(frozen=True)
class Mismatch:
    """원문에 용어집의 말이 있는데 번역문에 그 표기가 없음."""

    source: str
    expected: str


class Glossary:
    def __init__(self, entries: Iterable[GlossaryEntry] = ()) -> None:
        self._entries = tuple(entries)
        self._forms = tuple(dict(pair for e in self._entries for pair in e.forms()).items())
        self._speakers = self._speaker_table()
        self._known = {compact(form) for form, _ in self._forms} | {
            compact(part) for e in self._entries for part in self._name_parts(e)
        }
        # 긴 원어부터 찾는다. 한 글자 원어는 다른 낱말의 일부일 때가 많아 뺀다 (BR-U2-31, 32)
        searchable = {compact(form): (form, target) for form, target in self._forms if len(compact(form)) > 1}
        self._search = [(_pattern(key), pair) for key, pair in sorted(searchable.items(), key=lambda i: -len(i[0]))]

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> tuple[GlossaryEntry, ...]:
        return self._entries

    def forms(self) -> tuple[tuple[str, str], ...]:
        """모든 원어 → 표기. 파일에 적힌 순서이고 겹치는 원어는 한 번만."""
        return self._forms

    # ---------------------------------------------------------------- 화자

    @staticmethod
    def _name_parts(entry: GlossaryEntry) -> list[str]:
        """화자 표기를 띄어쓰기로 나눈 앞 · 뒤. 나눌 것이 없으면 빈 목록."""
        return [part for name in entry.speaker if len(name.split()) > 1 for part in name.split()]

    def _speaker_table(self) -> dict[str, str]:
        people = [e for e in self._entries if e.category == PERSON]
        partial: dict[str, set[str]] = {}
        for entry in people:
            for name in (*entry.short_forms, *self._name_parts(entry)):
                partial.setdefault(compact(name), set()).add(entry.target)
        # 두 사람 이상이 같이 쓰는 성 · 이름은 누구인지 알 수 없어 뺀다 (BR-U2-21)
        table = {name: next(iter(targets)) for name, targets in partial.items() if len(targets) == 1}
        table.update({compact(name): e.target for e in people for name in (e.source, *e.speaker)})
        return table

    def speaker_name(self, source_name: str) -> str | None:
        """원어 화자 → 한국어 전체 이름. 글자가 똑같을 때만 바꾸고 짐작하지 않는다 (BR-U2-22)."""
        return self._speakers.get(compact(source_name))

    def speech_of(self, source_name: str) -> str:
        """화자의 말투 설명. 모르는 화자이거나 설명이 없으면 빈 글."""
        name = self.speaker_name(source_name)
        found = [e.speech for e in self._entries if e.category == PERSON and e.speech and e.target == name]
        return "\n".join(found)

    # ---------------------------------------------------------------- 용어

    def contains(self, source: str) -> bool:
        """용어집에 있는 말인가 (후보 판정용). 일부만 겹치는 말은 아니다."""
        return compact(source) in self._known

    def terms_in(self, text: str) -> list[tuple[str, str]]:
        """글에 나온 원어 → 표기. 긴 말부터 찾고, 찾은 자리는 다시 세지 않는다."""
        rest = compact(text)
        found = []
        for pattern, pair in self._search:
            rest, count = pattern.subn("\0", rest)
            if count:
                found.append(pair)
        return found

    def check(self, result: TranslationResult) -> list[Mismatch]:
        """번역문에 용어집 표기가 없는 말. 번역문은 고치지 않는다 (BR-U2-34)."""
        translation = compact(result.translation)
        return [Mismatch(s, t) for s, t in self.terms_in(result.source) if compact(t) not in translation]


def shown_speaker(glossary: Glossary | None, result: TranslationResult) -> str:
    """화면에 보일 화자: 용어집 표기 → `???` 는 그대로 → 모델의 번역 (BR-U2-20 ~ 24)."""
    name = glossary.speaker_name(result.speaker_source) if glossary else None
    if name is not None:
        return name
    if result.speaker_source and not has_letters(result.speaker_source):
        return result.speaker_source
    return result.speaker_translation
