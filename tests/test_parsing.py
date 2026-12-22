"""ResponseParser 시험 (AC-04-4: 게임 · 모델 없이 가짜 응답으로 결과 형식 검증)."""

from __future__ import annotations

import pytest

from screen_translator.handlers.parsing import ParseError, TranslationResult, parse_translation

# NFR Requirements 확인 측정에서 실제로 받은 응답 (코드 블록으로 감쌈)
OBSERVED = (
    '```json\n{\n  "speaker_source": "ミケル",\n  "speaker_translation": "Mikel",\n'
    '  "source": "…ミナサンはウサギってご存知でちゅか？",\n'
    '  "translation": "…여러분은 토끼가 뭔지 아시나요?"\n}\n```'
)


def test_observed_code_fenced_response():
    result = parse_translation(OBSERVED)
    assert result == TranslationResult(
        speaker_source="ミケル",
        speaker_translation="Mikel",
        source="…ミナサンはウサギってご存知でちゅか？",
        translation="…여러분은 토끼가 뭔지 아시나요?",
    )


def test_surrounding_explanation_is_ignored():
    text = 'Here is the result:\n{"source": "はい", "translation": "네"}\nHope this helps {not json}.'
    result = parse_translation(text)
    assert (result.source, result.translation) == ("はい", "네")


def test_first_complete_object_wins():
    text = '{"source": "一", "translation": "하나"} {"source": "二", "translation": "둘"}'
    assert parse_translation(text).source == "一"


def test_invalid_brace_block_before_json_is_skipped():
    text = 'thinking {about it} then {"source": "あ", "translation": "아"}'
    assert parse_translation(text).translation == "아"


def test_braces_inside_strings_do_not_break_extraction():
    text = '{"source": "「{x}」", "translation": "「{x}」라고"}'
    assert parse_translation(text).source == "「{x}」"


@pytest.mark.parametrize(
    "body",
    [
        '{"source": "…", "translation": "…"}',
        '{"speaker_source": "", "speaker_translation": "", "source": "…", "translation": "…"}',
        '{"speaker_source": null, "source": "…", "translation": "…"}',
    ],
)
def test_speaker_may_be_missing_or_empty(body):
    result = parse_translation(body)
    assert result.speaker_source == "" and result.speaker_translation == ""


def test_values_are_trimmed_and_extra_fields_ignored():
    result = parse_translation(
        '{"speaker_source": " 日向 ", "speaker_translation": " 히나타 ", "source": " うん ", '
        '"translation": " 응 ", "note": "ignored"}'
    )
    assert result == TranslationResult("日向", "히나타", "うん", "응")


@pytest.mark.parametrize(
    "body",
    [
        '{"translation": "네"}',  # source 없음
        '{"source": "はい"}',  # translation 없음
        '{"source": "   ", "translation": "네"}',  # 공백뿐
        '{"source": "はい", "translation": ""}',
        '{"source": 1, "translation": "네"}',  # 문자열 아님
        '{"source": "はい", "translation": "네", "speaker_source": 3}',
    ],
)
def test_invalid_fields_are_parse_errors(body):
    with pytest.raises(ParseError):
        parse_translation(body)


@pytest.mark.parametrize("text", ["", "번역할 수 없습니다", "[1, 2]", '{"source": "unterminated"'])
def test_non_object_text_is_parse_error(text):
    with pytest.raises(ParseError):
        parse_translation(text)


# --- U1: 줄바꿈, 대사 없음 (BR-U1-40, 41)


def test_raw_newline_inside_string_is_read():
    assert parse_translation('{"source": "一\n二", "translation": "하나\n둘"}').source == "一\n二"


def test_both_empty_is_no_dialogue_only_when_allowed():
    text = '{"speaker_source": "???", "source": "", "translation": " "}'
    assert parse_translation(text, allow_empty=True).is_empty
    with pytest.raises(ParseError):
        parse_translation(text)


@pytest.mark.parametrize(
    "text",
    ['{"source": "はい", "translation": ""}', '{"source": "", "translation": "네"}', '{"source": ""}', "{}"],
)
def test_one_empty_or_missing_is_format_error(text):
    with pytest.raises(ParseError):
        parse_translation(text, allow_empty=True)
