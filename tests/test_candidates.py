"""고유명사 후보 시험 (BR-U2-50 ~ 58, AC-14-1 의 추출)."""

from __future__ import annotations

from datetime import datetime

import pytest

from screen_translator.glossary.candidates import Candidate, CandidateCollector, CandidateKind
from screen_translator.glossary.glossary import Glossary, GlossaryEntry
from screen_translator.handlers.parsing import TranslationResult

NOW = datetime(2026, 12, 22, 12, 0)
GLOSSARY = Glossary(
    [
        GlossaryEntry("person", "田中 眼蛇夢", "타나카 간다무", ("タナカ ガンダム",), {"田中": "타나카"}),
        GlossaryEntry("term", "超高校級", "초고교급"),
    ]
)


def extract(source, translation, speaker="", korean="", glossary=GLOSSARY):
    return CandidateCollector(glossary).extract(TranslationResult(speaker, korean, source, translation), NOW)


def words(*args, **kwargs):
    return [(c.source, c.translation) for c in extract(*args, **kwargs)]


def test_design_example():
    found = extract(
        "これぞ秘技“田中キングダム”だ！", '이것이야말로 비기 "타나카 킹덤"이다!', "タナカ ガンダム", "타나카 건담"
    )
    assert found == [Candidate("田中キングダム", "타나카 킹덤", CandidateKind.EMPHASIS, NOW)]


def test_unknown_speaker_is_a_candidate_with_the_model_translation():
    assert extract("はい", "네", "ソウダ カズイチ", "소다 카즈이치") == [
        Candidate("ソウダ カズイチ", "소다 카즈이치", CandidateKind.SPEAKER, NOW)
    ]


@pytest.mark.parametrize("speaker", ["タナカ ガンダム", "ガンダム", "???", "？？？", ""])
def test_known_or_nameless_speaker_is_not_a_candidate(speaker):
    assert extract("はい", "네", speaker, "무엇") == []


def test_glossary_word_is_skipped_but_partial_overlap_is_kept():
    assert words("“超高校級”と“超高校級の飼育委員”", "“초고교급”과 “초고교급 사육위원”") == [
        ("超高校級の飼育委員", "초고교급 사육위원")
    ]


@pytest.mark.parametrize("quote", ["『타워』", "“타워”", '"타워"', "‘타워’", "'타워'"])
def test_translation_may_use_other_marks(quote):
    assert words("『タワー』へ", f"{quote}로") == [("タワー", "타워")]


def test_different_number_of_marks_keeps_the_whole_sentence():
    (found,) = extract("『タワー』へ", "타워로")
    assert (found.source, found.translation, found.sentence) == ("タワー", "", ("『タワー』へ", "타워로"))


def test_quoted_sentences_and_symbols_are_skipped_without_shifting_pairs():
    assert words("『逃げろ！』と『……』と『タワー』", "『도망쳐!』와 『……』와 『타워』") == [("タワー", "타워")]


def test_only_the_outer_mark_counts():
    assert words("『謎の“塔”計画』", "『수수께끼의 “탑” 계획』") == [("謎の“塔”計画", "수수께끼의 “탑” 계획")]


def test_word_split_over_two_lines_is_joined_and_repeats_count_once():
    assert words("『謎の\n塔』と『謎の塔』", "『수수께끼의\n탑』과 『수수께끼의 탑』") == [("謎の塔", "수수께끼의 탑")]


def test_unclosed_mark_is_ignored():
    assert extract("『タワー", "『타워") == []


def test_without_glossary_everything_is_new():
    assert words("“超高校級”", "“초고교급”", "ウサミ", "우사미", glossary=None) == [
        ("ウサミ", "우사미"),
        ("超高校級", "초고교급"),
    ]
