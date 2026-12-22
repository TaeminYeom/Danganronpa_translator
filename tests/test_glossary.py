"""화자 표기 · 불일치 검사 시험 (BR-U2-07, 20 ~ 35, AC-08-1, AC-08-2, AC-09-2 ~ 4)."""

from __future__ import annotations

import pytest

from screen_translator.glossary.glossary import Glossary, GlossaryEntry, Mismatch, shown_speaker
from screen_translator.handlers.parsing import TranslationResult


def person(source, target, speaker, **short):
    return GlossaryEntry("person", source, target, (speaker,), short)


GLOSSARY = Glossary(
    [
        person("狛枝 凪斗", "코마에다 나기토", "コマエダ ナギト", 狛枝="코마에다", 凪斗="나기토"),
        person("田中 眼蛇夢", "타나카 간다무", "タナカ ガンダム", 田中="타나카"),
        person("日向 創", "히나타 하지메", "ヒナタ ハジメ", 日向="히나타", 創="하지메"),
        person("九頭龍 冬彦", "쿠즈류 후유히코", "クズリュウ フユヒコ", 九頭龍="쿠즈류"),
        person("九頭龍 菜摘", "쿠즈류 나츠미", "クズリュウ ナツミ", 九頭龍="쿠즈류"),
        GlossaryEntry("term", "コロシアイ修学旅行", "서로 죽이는 수학여행"),
        GlossaryEntry("term", "修学旅行", "수학여행"),
        GlossaryEntry("term", "ジャンＰ", "점P"),
    ]
)


def result(source="はい", translation="네", speaker="", korean=""):
    return TranslationResult(speaker, korean, source, translation)


@pytest.mark.parametrize(
    "read, expected",
    [
        ("コマエダ ナギト", "코마에다 나기토"),
        ("コマエダ　ナギト", "코마에다 나기토"),  # 전각 공백
        ("コマエダナギト", "코마에다 나기토"),
        ("ｺﾏｴﾀﾞ ﾅｷﾞﾄ", "코마에다 나기토"),  # 반각
        ("狛枝 凪斗", "코마에다 나기토"),
        ("コマエダ", "코마에다 나기토"),  # 성만
        ("ナギト", "코마에다 나기토"),
        ("狛枝", "코마에다 나기토"),
        ("フユヒコ", "쿠즈류 후유히코"),
        ("クズリュウ", None),  # 같은 성이 둘 (BR-U2-21)
        ("九頭龍", None),
        ("コマエグ ナギト", None),  # 비슷해도 짐작하지 않음 (BR-U2-22)
        ("修学旅行", None),  # 인명이 아님
        ("???", None),
        ("", None),
    ],
)
def test_speaker_name(read, expected):
    assert GLOSSARY.speaker_name(read) == expected


@pytest.mark.parametrize(
    "read, korean, expected",
    [
        ("タナカ ガンダム", "타나카 건담", "타나카 간다무"),
        ("???", "물음표", "???"),  # 그대로 (BR-U2-23)
        ("ソウダ カズイチ", "소다 카즈이치", "소다 카즈이치"),  # 용어집에 없음 → 모델의 번역
        ("", "", ""),
    ],
)
def test_shown_speaker(read, korean, expected):
    assert shown_speaker(GLOSSARY, result(speaker=read, korean=korean)) == expected


def test_shown_speaker_without_glossary():
    assert shown_speaker(None, result(speaker="タナカ ガンダム", korean="타나카 건담")) == "타나카 건담"


def test_check_finds_missing_spelling():
    assert GLOSSARY.check(result("田中が来た", "다나카가 왔다")) == [Mismatch("田中", "타나카")]
    assert GLOSSARY.check(result("田中が来た", "타나카가 왔다")) == []


def test_check_uses_longest_word_first():
    # 긴 말을 찾은 자리는 그 안의 짧은 말로 다시 세지 않음 (BR-U2-31)
    found = GLOSSARY.check(result("コロシアイ修学旅行の始まりだ", "살육 여행의 시작이다"))
    assert found == [Mismatch("コロシアイ修学旅行", "서로 죽이는 수학여행")]
    both = GLOSSARY.check(result("コロシアイ修学旅行は修学旅行か", "살육 여행은 여행인가"))
    assert [m.source for m in both] == ["コロシアイ修学旅行", "修学旅行"]


def test_check_ignores_line_breaks_spaces_and_width():
    assert GLOSSARY.check(result("これが修学\n旅行だ、ジャンPと", "이것이 수학 여행이다,\n점Ｐ와")) == []


def test_check_skips_single_character_words():
    assert GLOSSARY.check(result("創造する", "창조한다")) == []


def test_check_reports_a_word_once():
    assert len(GLOSSARY.check(result("田中、田中！", "다나카, 다나카!"))) == 1


def test_contains_is_exact_word_only():
    assert GLOSSARY.contains("修学旅行") and GLOSSARY.contains("修学 旅行")
    assert GLOSSARY.contains("クズリュウ")  # 누구인지 몰라도 아는 이름
    assert not GLOSSARY.contains("修学旅行委員")


@pytest.mark.parametrize(
    "text, found",
    [("クロは誰だ", True), ("「クロ」", True), ("犯人のクロ", True), ("バックログを開く", False), ("クローン", False), ("マクロ", False)],
)
def test_two_letter_katakana_is_not_found_inside_a_longer_word(text, found):
    """BR-U2-32: 도움말의 `バックログ` 를 `クロ` 로 보지 않는다."""
    glossary = Glossary([GlossaryEntry("term", "クロ", "검정"), GlossaryEntry("person", "モノクマ", "모노쿠마")])
    assert bool(glossary.terms_in(text)) == found
    assert glossary.terms_in("モノクマロック") == [("モノクマ", "모노쿠마")]
