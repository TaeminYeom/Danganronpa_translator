"""정보 화면 처리기 시험 (AC-19-2, BR-U4-23 ~ 26, 30 ~ 33, 35, PU4-P2)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from PIL import Image

from screen_translator.glossary.glossary import Glossary, GlossaryEntry
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.image_ops import RegionSpec
from screen_translator.handlers.panel import PanelHandler, UnknownHandler
from screen_translator.handlers.parsing import ParseError
from screen_translator.handlers.registry import HandlerRegistry
from screen_translator.translation.context import ContextEntry
from tests.panels import HELP, ITEMS

GLOSSARY = Glossary([GlossaryEntry("term", "超高校級", "초고교급")])
DIALOGUE = DialogueHandler(RegionSpec("bottom", 0, 0.5, 1, 0.5), 0.5, instruction="Translate.")
BLANK = Image.new("RGB", (400, 200))


def answer(**values):
    body = {"source": "名前\n説明", "translation": "이름\n설명", "speaker_source": "ウサミ", "speaker_translation": "우사미"}
    return json.dumps(body | values, ensure_ascii=False)


@pytest.mark.parametrize("handler", [PanelHandler(DIALOGUE, HELP), UnknownHandler(DIALOGUE)])
def test_request_starts_with_the_dialogue_request(handler):
    context = [ContextEntry("", "前の台詞", "앞 대사")]
    prepared = handler.crop(BLANK)
    [message] = handler.build_messages(prepared, GLOSSARY, context, task="REVIEW")
    prefix = DIALOGUE.prefix(GLOSSARY)
    assert message.text == f"{handler.prefix(GLOSSARY)}\nREVIEW" and message.text.startswith(prefix)
    assert "超高校級 = 초고교급" in prefix and "前の台詞" not in message.text
    assert handler.build_messages(prepared, GLOSSARY)[0].text == handler.prefix(GLOSSARY)
    assert "do not apply to this image" in message.text[len(prefix) :]
    assert (prepared.width, prepared.height) == (200, 100)  # 화면 전체, 프로필의 축소 비율


def test_each_kind_has_its_own_task():
    texts = {k: PanelHandler(DIALOGUE, replace(HELP, type=k)).task for k in ("menu", "item", "evidence")}
    assert len(set(texts.values())) == 3
    assert "name on the first line" not in texts["menu"]
    assert all("name on the first line" in texts[k] for k in ("item", "evidence"))


def test_note_and_scale_come_from_the_definition():
    handler = PanelHandler(DIALOGUE, replace(HELP, note="Read Q as Q.", scale=1.0, region=RegionSpec("r", 0, 0, 0.5, 1)))
    assert "About this screen: Read Q as Q." in handler.task and "About this screen" not in PanelHandler(DIALOGUE, HELP).task
    assert (handler.crop(BLANK).width, handler.crop(BLANK).height) == (200, 200)


def test_panel_has_no_speaker():
    result = PanelHandler(DIALOGUE, ITEMS).parse(answer())
    assert (result.speaker_source, result.speaker_translation, result.translation) == ("", "", "이름\n설명")
    assert result.screen_type == ""


@pytest.mark.parametrize(
    "given, kind", [("menu", "menu"), ("item", "item"), ("evidence", "evidence"), ("map", "menu"), (None, "menu"), (["x"], "menu")]
)
def test_unknown_screen_takes_the_kind_from_the_model(given, kind):
    result = UnknownHandler(DIALOGUE).parse(answer(screen_type=given))
    assert (result.screen_type, result.speaker_source) == (kind, "")


def test_unknown_screen_that_is_a_dialogue_keeps_its_speaker():
    result = UnknownHandler(DIALOGUE).parse(answer(screen_type="dialogue"))
    assert (result.screen_type, result.speaker_source, result.speaker_translation) == ("dialogue", "ウサミ", "우사미")


def test_no_text_to_read():
    empty = answer(screen_type="none", source="", translation="")
    assert UnknownHandler(DIALOGUE).parse(empty, allow_empty=True).is_empty
    with pytest.raises(ParseError):
        UnknownHandler(DIALOGUE).parse(empty)


def test_registry_uses_the_unknown_handler_for_a_removed_definition():
    registry, unknown, panel = HandlerRegistry(), UnknownHandler(DIALOGUE), PanelHandler(DIALOGUE, HELP)
    registry.register(DIALOGUE)
    registry.register(unknown)
    registry.register(panel, "panel:도움말")
    assert registry.get("panel:도움말") is panel and registry.get("dialogue") is DIALOGUE
    assert registry.get("panel:없음") is unknown and registry.get("menu") is unknown
