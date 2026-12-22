"""사람이 읽는 텍스트 파일: 날짜별 번역 기록, 용어집 후보 (BR-U3-41 ~ 44, 52 ~ 55, PU3-R4).

원본은 DB 다. 텍스트 파일은 `tools/show_records.py --rebuild-text` 로 다시 만들 수 있다.
"""

from __future__ import annotations

import logging
import os
from itertools import groupby
from pathlib import Path
from typing import Iterable

import yaml

from screen_translator.glossary.candidates import Candidate, CandidateKind
from screen_translator.glossary.glossary import PERSON, TERM, Glossary
from screen_translator.storage.records import DIALOGUE, OK, SCREEN_NAMES, TRIGGER_NAMES, LogRecord, SaveRequest
from screen_translator.storage.store import TranslationStore

log = logging.getLogger(__name__)

_CANDIDATE_HEAD = """\
# 용어집에 없는 고유명사 후보. 프로그램이 다시 쓰는 파일이므로 여기서 고치지 말고,
# 필요한 항목을 용어집 (glossary.yaml) 의 entries 로 옮기세요. 옮긴 항목은 여기에서 빠집니다
"""


def _indented(text: str) -> list[str]:
    return [f"  {line}" for line in text.splitlines()]


def format_record(record: LogRecord) -> str:
    """기록 1건의 글. 뒤에 빈 줄이 하나 붙는다."""
    notes = [
        *(["캐시"] if record.from_cache else []),
        *(["나타나는 중"] if record.partial else []),
        *(["서버를 기다림"] if record.waited_recovery else []),
        *([f"재번역 {record.retry_count}회"] if record.retry_count else []),
    ]
    head = f"[{record.finished_at:%H:%M:%S}] {TRIGGER_NAMES[record.trigger]} {record.elapsed_s:.2f}초"
    lines = [head + (f" ({', '.join(notes)})" if notes else "")]
    if record.status != OK:
        return "\n".join([*lines, f"  번역 실패 ({record.status})", "", ""])
    if record.screen_type == DIALOGUE:
        lines += [record.speaker or record.speaker_source or "(화자 미확인)"]
    else:
        lines += [f"({SCREEN_NAMES.get(record.screen_type, record.screen_type)})"]
    lines += [*_indented(record.source), *_indented(record.translation)]
    lines += [f"  ! 용어집과 다름: {m.source} = {m.expected}" for m in record.mismatches]
    lines += [f"  ! 재번역 이유: {reason}" for reason in record.review_reasons]
    return "\n".join([*lines, "", ""])


def _replace(path: Path, text: str) -> None:
    """임시 파일에 다 쓴 뒤 바꿔 끼운다. 도중에 꺼져도 반쪽 파일이 남지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


class TextFiles:
    def __init__(self, folder: Path) -> None:
        """folder: `data/` 폴더."""
        self._folder = Path(folder)

    def record_path(self, record: LogRecord) -> Path:
        return self._folder / "records" / record.profile / f"{record.finished_at:%Y-%m-%d}.txt"

    def candidate_path(self, profile: str) -> Path:
        return self._folder / "candidates" / f"{profile}.yaml"

    def append(self, record: LogRecord) -> None:
        path = self.record_path(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(format_record(record))

    def rebuild(self, records: Iterable[LogRecord]) -> int:
        """기록 파일을 다시 만든다. records 는 시각 순서. 만든 파일 수를 돌려준다.

        DB 를 새로 만든 적이 있으면 텍스트에만 남은 기록이 있을 수 있어, 내용이 달라지는 파일은 `.bak` 으로 남긴다.
        """
        count = 0
        for path, group in groupby(records, key=self.record_path):
            text = "".join(format_record(r) for r in group)
            if path.is_file() and path.read_text(encoding="utf-8") != text:
                _keep(path)
            _replace(path, text)
            count += 1
        return count

    def write_candidates(self, profile: str, candidates: Iterable[Candidate], glossary: Glossary | None) -> int:
        """후보 파일을 다시 쓴다. 그사이 용어집에 들어간 말은 뺀다. 쓴 후보 수를 돌려준다."""
        entries = [_entry(c) for c in candidates if not (glossary and glossary.contains(c.source))]
        body = yaml.safe_dump({"entries": entries}, allow_unicode=True, sort_keys=False, width=1000)
        _replace(self.candidate_path(profile), _CANDIDATE_HEAD + body)
        return len(entries)


def _keep(path: Path) -> None:
    number = 1
    while (kept := path.with_name(f"{path.name}.bak{number}")).exists():
        number += 1
    path.rename(kept)


def _entry(candidate: Candidate) -> dict[str, object]:
    """용어집 항목과 같은 형식 (BR-U3-53)."""
    note = f"플레이 중 후보, 처음 나온 시각 {candidate.first_seen:%Y-%m-%d %H:%M}"
    if candidate.sentence:
        source, translation = (" ".join(text.split()) for text in candidate.sentence)
        note += f". 번역을 찾지 못함. 대사: {source} -> {translation}"
    return {
        "category": PERSON if candidate.kind is CandidateKind.SPEAKER else TERM,
        "source": candidate.source,
        "target": candidate.translation,
        "evidence": [],
        "note": note,
    }


class RecordKeeper:
    """DB 저장과 텍스트 파일을 함께 맡는다. 한쪽이 실패해도 다른 쪽은 저장한다 (BR-U3-93)."""

    def __init__(self, store: TranslationStore, texts: TextFiles) -> None:
        self.store = store
        self._texts = texts

    def save(self, request: SaveRequest, glossary: Glossary | None) -> bool:
        """모두 저장했으면 True."""
        stored, changed = self.store.save(request)
        written = self._try("기록", lambda: self._texts.append(request.record))
        if changed:
            written &= self.refresh_candidates(request.record.profile, glossary)
        return stored and written

    def refresh_candidates(self, profile: str, glossary: Glossary | None) -> bool:
        """후보 파일을 지금 용어집에 맞춰 다시 쓴다. 쓸 후보도 이전 파일도 없으면 만들지 않는다."""

        def write() -> None:
            candidates = self.store.candidates(profile)
            if candidates or self._texts.candidate_path(profile).is_file():
                self._texts.write_candidates(profile, candidates, glossary)

        return self._try("후보", write)

    @staticmethod
    def _try(what: str, action) -> bool:
        try:
            action()
            return True
        except Exception as exc:
            log.error("%s 텍스트 파일을 쓰지 못함: %s", what, exc, extra={"repeat_key": f"text {what}"})
            return False

    def close(self) -> None:
        self.store.close()
