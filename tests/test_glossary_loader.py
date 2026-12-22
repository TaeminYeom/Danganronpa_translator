"""용어집 읽기 시험 (BR-U2-01 ~ 05, AC-10-1 ~ 3, NFR-U2-30, 51, 60)."""

from __future__ import annotations

from pathlib import Path

import pytest

from screen_translator.config.store import ConfigError
from screen_translator.glossary.loader import load_glossary, open_glossary

SDR2 = Path(__file__).resolve().parent.parent / "profiles" / "sdr2"

GOOD = """\
sources:
  wiki: https://example.com
entries:
  - category: person
    source: 日向 創
    target: 히나타 하지메
    speaker: ヒナタ ハジメ
    short_forms: {日向: 히나타, 創: 하지메}
    speech: 평범한 반말
    evidence: [wiki]
  - category: term
    source: 超高校級
    target: 초고교급
    evidence: []
    note: 직접 정함
"""


@pytest.fixture
def load(tmp_path):
    def run(text: str, encoding: str = "utf-8"):
        path = tmp_path / "glossary.yaml"
        path.write_text(text, encoding=encoding)
        return load_glossary(path)

    return run


@pytest.fixture
def problems(load):
    def run(text: str) -> list[str]:
        with pytest.raises(ConfigError) as caught:
            load(text)
        return [f"{i.item}: {i.reason}" for i in caught.value.issues]

    return run


def entry(body: str) -> str:
    return "sources: {wiki: https://example.com}\nentries:\n  - " + body.replace("\n", "\n    ")


def test_reads_all_fields(load):
    glossary = load(GOOD)
    person, term = glossary.entries()
    assert (person.category, person.source, person.target) == ("person", "日向 創", "히나타 하지메")
    assert person.speaker == ("ヒナタ ハジメ",) and dict(person.short_forms) == {"日向": "히나타", "創": "하지메"}
    assert person.speech == "평범한 반말" and person.evidence == ("wiki",)
    assert (term.speaker, dict(term.short_forms), term.speech, term.evidence) == ((), {}, "", ())
    assert glossary.forms() == (
        ("日向 創", "히나타 하지메"), ("日向", "히나타"), ("創", "하지메"), ("ヒナタ ハジメ", "히나타 하지메"),
        ("超高校級", "초고교급"),
    )  # fmt: skip


def test_glossary_cannot_be_changed_after_loading(load):
    person = load(GOOD).entries()[0]
    with pytest.raises(AttributeError):
        person.target = "x"
    with pytest.raises(TypeError):
        person.short_forms["日向"] = "x"


def test_file_saved_by_notepad_and_several_speakers(load):
    text = GOOD.replace("speaker: ヒナタ ハジメ", "speaker: [ヒナタ ハジメ, ヒナタ]")
    assert load(text, encoding="utf-8-sig").entries()[0].speaker == ("ヒナタ ハジメ", "ヒナタ")


@pytest.mark.parametrize("text", ["", "# 설명만 있음\n", "entries:\n", "entries: []\n"])
def test_empty_file_is_an_empty_glossary(load, text):
    assert len(load(text)) == 0


@pytest.mark.parametrize(
    "body, expected",
    [
        ("category: term\nsource: 学園\nevidence: [wiki]", "빠진 항목: target"),
        ("category: term\nsource: 学園\ntarget: 학원\nevidence: [wiki]\ntaget: 학원", "모르는 항목: taget"),
        ("category: thing\nsource: 学園\ntarget: 학원\nevidence: [wiki]", "person, place, term 중 하나"),
        ("category: term\nsource: 13\ntarget: 십삼\nevidence: [wiki]", "source 은(는) 글자여야 함: 13. 따옴표로"),
        ("category: term\nsource: 学園\ntarget: No\nevidence: [wiki]", "target 은(는) 글자여야 함"),
        ("category: term\nsource: 学園\ntarget:\nevidence: [wiki]", "target 이(가) 비어 있음"),
        ("category: term\nsource: 学園\ntarget: 가\ntarget: 나\nevidence: [wiki]", "target 을(를) 두 번 적음"),
        ("category: term\nsource: 学園\ntarget: 학원\nevidence: [book]", "'book' 이(가) sources 에 없음"),
        ("category: term\nsource: 学園\ntarget: 학원\nevidence: []", "note 에 이유를"),
        ("category: term\nsource: 学園\ntarget: 학원\nevidence: wiki", "evidence 은(는) [가, 나] 같은 목록"),
        ("category: term\nsource: 学園\ntarget: 학원\nevidence: [wiki]\nspeech: 반말", "speech 은(는) 인명"),
        (
            "category: person\nsource: 日向 創\ntarget: 히나타 하지메\nevidence: [wiki]\nshort_forms: [日向]",
            "short_forms 는 {원어: 표기}",
        ),
        (
            "category: person\nsource: 日向 創\ntarget: 히나타\nevidence: [wiki]\nshort_forms: {日向: 가, 日向: 나}",
            "日向 을(를) 두 번 적음",
        ),
    ],
)
def test_each_problem_names_the_entry_and_reason(problems, body, expected):
    found = problems(entry(body))
    assert len(found) == 1 and expected in found[0]
    assert found[0].startswith("1번째 항목 (") and "3번째 줄)" in found[0]


def test_same_word_with_different_spellings_is_a_conflict(problems):
    # 띄어쓰기 · 전각 차이는 같은 원어로 봄 (BR-U2-07)
    found = problems(
        entry("category: term\nsource: ジャンＰ\ntarget: 점P\nevidence: [wiki]")
        + "\n  - category: term\n    source: ジャン P\n    target: 점프\n    evidence: [wiki]\n"
    )
    assert len(found) == 1
    assert "2번째 항목 (ジャン P, 7번째 줄)" in found[0] and "'점프'" in found[0] and "1번째 항목" in found[0]


def test_same_word_with_the_same_spelling_is_allowed(load):
    text = GOOD + "  - {category: person, source: 日向 夏美, target: 히나타 나츠미, short_forms: {日向: 히나타}, evidence: [wiki]}\n"
    assert len(load(text)) == 3


def test_all_problems_are_reported_together(problems):
    found = problems(
        "sources: {wiki: https://example.com}\n"
        "extra: 1\n"
        "entries:\n"
        "  - {category: term, source: 学園, evidence: [wiki]}\n"
        "  - {category: term, source: 13, target: 십삼, evidence: [book]}\n"
        "  - 그냥 글\n"
        "  - {category: term, source: 島, target: 섬, evidence: [wiki]}\n"
        "  - {category: term, source: 島, target: 아일랜드, evidence: [wiki]}\n"
    )
    joined = "\n".join(found)
    for text in ("extra", "빠진 항목: target", "글자여야 함: 13", "'book'", "3번째 항목", "'島' 의 표기가 서로 다름"):
        assert text in joined
    assert len(found) == 6


@pytest.mark.parametrize(
    "text, expected",
    [
        ("sources: {}\nentries:\n  - source: '学園\n", "번째 줄"),
        ("- 목록\n", "sources 와 entries"),
        ("entries: 글\n", "목록이어야 함"),
        ("sources: 글\nentries: []\n", "이름: 주소"),
    ],
)
def test_broken_file(problems, text, expected):
    assert any(expected in p for p in problems(text))


def test_missing_file_or_setting_runs_without_glossary(tmp_path):
    assert open_glossary(tmp_path, None)[0] is None
    glossary, notice = open_glossary(tmp_path, "glossary.yaml")
    assert glossary is None and "없어 용어집 없이" in notice


def test_shipped_glossary_is_valid():
    """형식 · 충돌만 본다. 표기는 사용자가 고칠 수 있으므로 시험하지 않는다 (PU2-T2)."""
    glossary, notice = open_glossary(SDR2, "glossary.yaml")
    assert glossary is not None and len(glossary) > 0 and str(len(glossary)) in notice
