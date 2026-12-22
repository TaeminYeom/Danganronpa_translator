"""DialogueHandler 시험 (AC-04-1 첫 버전, AC-04-4)."""

from __future__ import annotations

import pytest
from PIL import Image

from screen_translator.handlers.dialogue import DIALOGUE_INSTRUCTION, DIALOGUE_STACKED_INSTRUCTION, DialogueHandler
from screen_translator.handlers.image_ops import FULL_REGION, RegionError, RegionPart, RegionSpec, StackedRegion
from screen_translator.handlers.parsing import ParseError
from screen_translator.translation.model_client import ModelResponse


def response(text: str) -> ModelResponse:
    return ModelResponse(text, 0, 1.0, 0.5, 10, 0, 5, "stop")


def test_build_messages_has_one_user_message_with_png_and_instruction():
    handler = DialogueHandler(FULL_REGION, 0.5)
    prepared = handler.crop(Image.new("RGB", (200, 100)))
    messages = handler.build_messages(prepared)

    assert len(messages) == 1
    message = messages[0]
    assert message.role == "user"
    assert "speaker_translation" in message.text and "Korean" in message.text
    assert len(message.images) == 1
    assert message.images[0].mime == "image/png"
    assert message.images[0].data.startswith(b"\x89PNG")
    assert (prepared.width, prepared.height) == (100, 50)


def test_parse_accepts_model_response_or_text():
    handler = DialogueHandler(FULL_REGION)
    body = '{"speaker_source": "ウサミ", "speaker_translation": "우사미", "source": "はい", "translation": "네"}'
    assert handler.parse(response(body)).speaker_translation == "우사미"
    assert handler.parse(body).translation == "네"


def test_parse_error_propagates():
    with pytest.raises(ParseError):
        DialogueHandler(FULL_REGION).parse(response("no json"))


def test_glossary_and_context_not_supported_yet():
    handler = DialogueHandler(FULL_REGION)
    prepared = handler.crop(Image.new("RGB", (10, 10)))
    with pytest.raises(NotImplementedError):
        handler.build_messages(prepared, glossary=["x"])


def test_invalid_settings_rejected_at_construction():
    with pytest.raises(RegionError):
        DialogueHandler(RegionSpec("bad", 0.5, 0, 0.6, 1))
    with pytest.raises(RegionError):
        DialogueHandler(FULL_REGION, scale=0)


def test_request_tag_is_appended_after_instruction():
    handler = DialogueHandler(FULL_REGION)
    prepared = handler.crop(Image.new("RGB", (10, 10)))
    plain = handler.build_messages(prepared)[0].text
    tagged = handler.build_messages(prepared, request_tag="abc123")[0].text
    assert tagged.startswith(plain)
    assert tagged.endswith("(request id: abc123)")


def test_instruction_asks_for_single_line_json_without_code_block():
    text = DialogueHandler(FULL_REGION).build_messages(
        DialogueHandler(FULL_REGION).crop(Image.new("RGB", (10, 10)))
    )[0].text
    assert "single line" in text and "no code block" in text


STACKED = StackedRegion(
    "dialogue_stacked",
    (RegionPart(RegionSpec("strip", 0, 0.36, 0.08, 0.5), 90), RegionPart(RegionSpec("band", 0, 0.66, 1, 0.34))),
)


def test_instruction_follows_region_kind():
    assert DialogueHandler(FULL_REGION).instruction == DIALOGUE_INSTRUCTION
    stacked = DialogueHandler(STACKED, 0.5)
    assert stacked.instruction == DIALOGUE_STACKED_INSTRUCTION
    text = stacked.build_messages(stacked.crop(Image.new("RGB", (2560, 1440))), request_tag="t1")[0].text
    assert text.startswith(DIALOGUE_STACKED_INSTRUCTION) and text.endswith("(request id: t1)")
    assert "rotated" in text and '"???" is a valid speaker name' in text


def test_both_instructions_share_single_line_json_format():
    for text in (DIALOGUE_INSTRUCTION, DIALOGUE_STACKED_INSTRUCTION):
        assert text.endswith('"translation": "natural Korean translation of the dialogue"}')
        assert "single line" in text


def test_single_region_instruction_unchanged_from_measured_text():
    # 첫 측정 · 재측정 (20261221-212329 · 214513) 에 쓴 문구 그대로여야 기록과 비교 가능
    assert DIALOGUE_INSTRUCTION.startswith(
        "This image is a screenshot from the Japanese game Super Danganronpa 2. Translate it into Korean.\n"
        "- The speaker's name, if any, is written vertically on the left side of the dialogue area.\n"
        "- The dialogue text is in the dialogue box at the bottom.\n"
        "Return only one JSON object on a single line"
    )


def test_shipped_profile_instruction_equals_measured_one():
    """프로필로 옮긴 지시문이 U0 에서 측정한 문구와 글자까지 같아야 품질 · 속도 결과가 그대로 유효함."""
    from pathlib import Path

    from screen_translator.config.store import ConfigStore

    root = Path(__file__).resolve().parent.parent
    _, profile = ConfigStore(root / "config" / "settings.yaml", root / "profiles").load("sdr2")
    handler = DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction)
    assert handler.instruction == DIALOGUE_STACKED_INSTRUCTION


def test_registry_falls_back_to_dialogue():
    from screen_translator.handlers.registry import HandlerRegistry

    registry, handler = HandlerRegistry(), DialogueHandler(FULL_REGION)
    registry.register(handler)
    assert registry.get("dialogue") is handler and registry.get("unknown") is handler
