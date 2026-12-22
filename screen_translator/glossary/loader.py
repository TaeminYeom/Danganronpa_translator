"""용어집 파일 읽기와 검사 (BR-U2-01 ~ 05, PU2-R1).

사용자가 직접 고치는 파일이므로 오류를 모두 모아, 몇 번째 항목 · 몇 번째 줄의 무엇이 잘못됐는지 알린다.
파일은 읽기만 한다 (BR-U2-06).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from screen_translator.config.store import ConfigError, ConfigIssue
from screen_translator.glossary.glossary import CATEGORIES, PERSON, Glossary, GlossaryEntry
from screen_translator.glossary.text import compact

_REQUIRED = ("category", "source", "target", "evidence")
_PERSON_ONLY = ("speaker", "short_forms", "speech")
_KEYS = (*_REQUIRED, *_PERSON_ONLY, "note")


def open_glossary(folder: Path, glossary_path: str | None) -> tuple[Glossary | None, str]:
    """프로필 폴더의 용어집과 사용자에게 보일 안내. 파일이 없으면 용어집 없이 실행한다 (BR-U2-01)."""
    if glossary_path is None:
        return None, "프로필에 용어집 (glossary_path) 이 없어 용어집 없이 실행합니다"
    path = Path(folder) / glossary_path
    if not path.is_file():
        return None, f"용어집 파일 {path.as_posix()} 이 없어 용어집 없이 실행합니다"
    glossary = load_glossary(path)
    return glossary, f"용어집: 항목 {len(glossary)}개"


def load_glossary(path: Path) -> Glossary:
    """용어집을 읽는다. 오류가 있으면 모두 모아 ConfigError."""
    return _Loader(Path(path)).load()


class _Loader:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._issues: list[ConfigIssue] = []

    def _fail(self, item: str, reason: str) -> None:
        self._issues.append(ConfigIssue(self._path.as_posix(), item, reason))

    def load(self) -> Glossary:
        data, lines = self._read()
        entries = self._entries(data, lines)
        if self._issues:
            raise ConfigError(self._issues)
        return Glossary(entries)

    # ---------------------------------------------------------------- YAML

    def _read(self) -> tuple[dict[str, Any], list[int]]:
        """파일 내용과 항목마다의 줄 번호."""
        try:
            # utf-8-sig: 메모장이 붙이는 BOM 을 받아들인다
            loader = yaml.SafeLoader(self._path.read_text(encoding="utf-8-sig"))
            node = loader.get_single_node()
            data = {} if node is None else loader.construct_document(node)
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            self._fail("", f"YAML 형식이 맞지 않음{f' ({mark.line + 1}번째 줄)' if mark else ''}")
            return {}, []
        except (OSError, ValueError) as exc:  # 날짜처럼 보이는 잘못된 값도 ValueError
            self._fail("", f"읽을 수 없음: {exc}")
            return {}, []
        if data is None:
            return {}, []
        if not isinstance(data, dict):
            self._fail("", "sources 와 entries 가 있어야 함")
            return {}, []
        lines: list[int] = []
        for key, value in self._pairs(node, "파일 맨 바깥"):
            if key == "sources":
                self._pairs(value, "sources")
            if key == "entries" and isinstance(value, yaml.SequenceNode):
                lines = [entry.start_mark.line + 1 for entry in value.value]
                for number, entry in enumerate(value.value, 1):
                    label = self._label(number, lines, self._source_of(entry))
                    for name, inner in self._pairs(entry, label):
                        if name == "short_forms":
                            self._pairs(inner, label)
        return data, lines

    def _pairs(self, node: yaml.Node, where: str) -> list[tuple[str, yaml.Node]]:
        """이름 → 값. 두 번 적은 이름은 PyYAML 이 뒤의 값으로 조용히 바꾸므로 여기서 찾는다."""
        if not isinstance(node, yaml.MappingNode):
            return []
        pairs = [(str(key.value), value) for key, value in node.value]
        names = [name for name, _ in pairs]
        for name in dict.fromkeys(n for n in names if names.count(n) > 1):
            self._fail(where, f"{name} 을(를) 두 번 적음")
        return pairs

    @staticmethod
    def _source_of(entry: yaml.Node) -> Any:
        if isinstance(entry, yaml.MappingNode):
            for key, value in entry.value:
                if key.value == "source" and isinstance(value, yaml.ScalarNode):
                    return value.value
        return None

    @staticmethod
    def _label(number: int, lines: list[int], source: Any) -> str:
        name = f"{source}, " if isinstance(source, str) and source.strip() else ""
        return f"{number}번째 항목 ({name}{lines[number - 1]}번째 줄)"

    # ---------------------------------------------------------------- 항목

    def _entries(self, data: dict[str, Any], lines: list[int]) -> list[GlossaryEntry]:
        for name in data:
            if name not in ("sources", "entries"):
                self._fail(str(name), "모르는 항목. sources 와 entries 만 쓸 수 있음")
        sources = data.get("sources") or {}
        if not isinstance(sources, dict):
            self._fail("sources", "`이름: 주소` 형식이어야 함")
            sources = {}
        raw_entries = data.get("entries") or []
        if not isinstance(raw_entries, list):
            self._fail("entries", "`- category: ...` 로 시작하는 목록이어야 함")
            return []
        entries: list[GlossaryEntry] = []
        seen: dict[str, tuple[str, str, str]] = {}  # 비교용 원어 → (원어, 표기, 항목)
        for number, raw in enumerate(raw_entries, 1):
            source = raw.get("source") if isinstance(raw, dict) else None
            label = self._label(number, lines, source)
            entry = self._entry(label, raw, set(sources))
            if entry is None:
                continue
            entries.append(entry)
            for form, target in entry.forms():
                first = seen.setdefault(compact(form), (form, target, label))
                if compact(first[1]) != compact(target):
                    self._fail(label, f"'{form}' 의 표기가 서로 다름: '{target}', {first[2]} 에서는 '{first[1]}'")
        return entries

    def _entry(self, label: str, raw: Any, sources: set[Any]) -> GlossaryEntry | None:
        if not isinstance(raw, dict):
            self._fail(label, "`이름: 값` 형식이어야 함")
            return None
        before = len(self._issues)
        for name in raw:
            if name not in _KEYS:
                self._fail(label, f"모르는 항목: {name}")
        for name in _REQUIRED:
            if name not in raw:
                self._fail(label, f"빠진 항목: {name}")
        category = self._text(label, "category", raw.get("category"), "category" in raw)
        if category and category not in CATEGORIES:
            self._fail(label, f"category 는 {', '.join(CATEGORIES)} 중 하나여야 함: {category}")
        values = {name: raw[name] for name in _KEYS if raw.get(name) is not None}
        if category and category != PERSON:
            for name in _PERSON_ONLY:
                if name in values:
                    self._fail(label, f"{name} 은(는) 인명 (person) 에만 씀")
        evidence = self._texts(label, "evidence", raw.get("evidence"), "evidence" in raw)
        note = self._text(label, "note", values.get("note"), "note" in values)
        for name in evidence:
            if name not in sources:
                self._fail(label, f"evidence 의 '{name}' 이(가) sources 에 없음")
        if raw.get("evidence") == [] and not note:
            self._fail(label, "evidence 가 비어 있으면 note 에 이유를 적어야 함 (예: note: 직접 정함)")
        speaker = values.get("speaker")
        entry = GlossaryEntry(
            category=category,
            source=self._text(label, "source", raw.get("source"), "source" in raw),
            target=self._text(label, "target", raw.get("target"), "target" in raw),
            speaker=self._texts(label, "speaker", [speaker] if isinstance(speaker, str) else speaker, "speaker" in values),
            short_forms=self._short_forms(label, values.get("short_forms")),
            speech=self._text(label, "speech", values.get("speech"), "speech" in values),
            evidence=evidence,
            note=note,
        )
        return entry if len(self._issues) == before else None

    def _text(self, label: str, name: str, value: Any, given: bool) -> str:
        if not given:
            return ""
        if value is None or (isinstance(value, str) and not value.strip()):
            self._fail(label, f"{name} 이(가) 비어 있음")
            return ""
        if not isinstance(value, str):
            self._fail(label, f"{name} 은(는) 글자여야 함: {value}. 따옴표로 감싸 주세요")
            return ""
        return " ".join(value.split())

    def _texts(self, label: str, name: str, value: Any, given: bool) -> tuple[str, ...]:
        if not given:
            return ()
        if not isinstance(value, list):
            self._fail(label, f"{name} 은(는) [가, 나] 같은 목록이어야 함")
            return ()
        return tuple(text for item in value if (text := self._text(label, name, item, True)))

    def _short_forms(self, label: str, value: Any) -> dict[str, str]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            self._fail(label, "short_forms 는 {원어: 표기} 형식이어야 함")
            return {}
        forms = {}
        for source, target in value.items():
            key = self._text(label, "short_forms 의 원어", source, True)
            text = self._text(label, f"short_forms 의 {source}", target, True)
            if key and text:
                forms[key] = text
        return forms
