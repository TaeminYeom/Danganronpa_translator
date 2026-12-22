"""요청 글 구성 시험 (BR-U2-10 ~ 19, AC-09-1, AC-10-4, NFR-U2-02, 10 ~ 12, 51)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from screen_translator.config.store import ConfigStore
from screen_translator.glossary.glossary import Glossary, GlossaryEntry
from screen_translator.glossary.loader import load_glossary
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.prompt import TOKEN_LIMIT, PromptBuilder, estimate_tokens, text_was_dropped
from screen_translator.translation.context import ContextEntry

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = Glossary(
    [
        GlossaryEntry("person", "宇佐美", "우사미", ("ウサミ",), speech="문장 끝을 '~츄' 로 맺음", note="비밀 설명"),
        GlossaryEntry("term", "超高校級", "초고교급"),
    ]
)
CONTEXT = [ContextEntry("우사미", "はい\nそうです", "네\n그래요"), ContextEntry("", "鐘が鳴った", "종이 울렸다")]


def builder():
    return PromptBuilder("Translate.\n", "Return JSON.")


def big_glossary(count):
    return Glossary(GlossaryEntry("term", f"架空用語{i}番", f"가공용어{i}번") for i in range(count))


def test_order_and_contents():
    lines = builder().build(GLOSSARY, CONTEXT).split("\n")
    assert lines[0] == "Translate."
    assert lines[1].startswith("Glossary") and "Do not add" in lines[1]
    assert lines[2:5] == ["宇佐美 = 우사미", "ウサミ = 우사미", "超高校級 = 초고교급"]
    assert lines[5].startswith("Speech styles") and "only when that person is the speaker" in lines[5]
    assert lines[6:8] == ["ウサミ: 문장 끝을 '~츄' 로 맺음", "Return JSON."]
    assert lines[8].startswith("Previous dialogue") and "Do not repeat or translate" in lines[8]
    assert lines[9:] == ["우사미: はい そうです -> 네 그래요", "鐘が鳴った -> 종이 울렸다"]


def test_notes_are_not_sent():
    assert "비밀 설명" not in builder().build(GLOSSARY)


def test_empty_parts_leave_no_headings():
    assert builder().build() == builder().build(Glossary(), []) == "Translate.\nReturn JSON."
    assert "Speech" not in builder().build(Glossary([GlossaryEntry("term", "島", "섬")]))


def test_beginning_is_identical_for_every_request():
    prompt = builder()
    first = prompt.prefix(GLOSSARY)
    assert prompt.build(GLOSSARY, CONTEXT).startswith(first + "\n")
    assert prompt.prefix(GLOSSARY) is first  # 다시 만들지 않음
    changed = prompt.prefix(big_glossary(1))
    assert "架空用語0番" in changed and "超高校級" not in changed


def test_oldest_lines_are_dropped_when_too_long(caplog):
    caplog.set_level(logging.INFO)
    context = [ContextEntry("", f"{i}番" + "あ" * 1000, "아" * 1000) for i in range(5)]
    text = builder().build(None, context)
    assert estimate_tokens(text) <= TOKEN_LIMIT
    assert "0番" not in text and "1番" not in text and "2番" in text and "4番" in text
    assert "2개" in caplog.text and "あ" not in caplog.text  # 내용은 남기지 않음


def test_heading_is_dropped_when_no_line_fits():
    huge = [ContextEntry("", "あ" * 7000, "아")]
    assert builder().build(GLOSSARY, huge) == builder().build(GLOSSARY)


def test_estimate():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abc") == 1 and estimate_tokens("가나 あ") == 4


def test_too_long_glossary_tells_how_much_to_cut():
    glossary = big_glossary(1000)
    message = builder().too_long(glossary)
    assert message is not None and "한도 6,500" in message
    count = int(message.split("약 ")[1].split("개")[0])
    assert builder().too_long(big_glossary(1000 - count)) is None
    assert builder().too_long(big_glossary(1000 - count + 20)) is not None
    assert builder().too_long(GLOSSARY) is None


@pytest.mark.parametrize(
    "tokens, dropped",
    [(2557, False), (204, True), (None, False)],  # 측정한 값 (2026-12-22)
)
def test_dropped_text_is_detected(tokens, dropped):
    text = "あ" * 2648
    assert text_was_dropped(text, tokens) is dropped


def test_short_requests_are_not_checked():
    assert not text_was_dropped("あ" * 400, 10)


def test_shipped_glossary_fits_in_the_limit():
    _, profile = ConfigStore(ROOT / "config" / "settings.yaml", ROOT / "profiles").load("sdr2")
    handler = DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction)
    glossary = load_glossary(ROOT / "profiles" / "sdr2" / profile.glossary_path)
    assert handler.prompt.too_long(glossary) is None
