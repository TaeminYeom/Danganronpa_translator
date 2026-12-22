"""DisplayBoard 시험 (AC-05-1, AC-05-2, BR-U1-49 ~ 57)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from screen_translator.capture.source import Frame
from screen_translator.display.board import FAILED_TEXT, DisplayBoard, DisplayOptions
from screen_translator.display.messages import DisplayQueue, OptionsUpdate, StatusKind, StatusUpdate, ToggleSource
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationJob, TranslationOutcome, Trigger


def outcome(kind, dialogue_id=None, trigger=Trigger.AUTO, result=None, error=None, detail=""):
    job = TranslationJob(1, trigger, Frame(1, None, 0.0), 0.0, dialogue_id)
    return TranslationOutcome(job, kind, 0.8, result=result, error_kind=error, error_detail=detail)


def ok(text, dialogue_id=None, source=None, speaker=("ウサミ", "우사미")):
    result = TranslationResult(speaker[0], speaker[1], source or f"{text}の原文", text)
    return outcome(OutcomeKind.OK, dialogue_id, result=result)


def failed(kind, dialogue_id=None, detail=""):
    return outcome(OutcomeKind.FAILED, dialogue_id, error=kind, detail=detail)


def board(*messages, **options):
    made = DisplayBoard(DisplayOptions(base_url="http://127.0.0.1:11501/v1", **options))
    for message in messages:
        made.apply(message)
    return made


def texts(made):
    return [line.translation for line in made.lines]


def test_keeps_recent_lines_oldest_first():
    made = board(*(ok(str(n), n) for n in range(7)), lines=5)
    assert texts(made) == ["2", "3", "4", "5", "6"]


@pytest.mark.parametrize(
    "speaker, shown", [(("ウサミ", "우사미"), "우사미"), (("ウサミ", ""), "ウサミ"), (("", ""), "(화자 미확인)")]
)
def test_speaker_choice(speaker, shown):
    assert board(ok("a", 1, speaker=speaker)).lines[0].speaker_text == shown


def test_failed_line_has_no_speaker():
    assert board(failed(ErrorKind.TIMEOUT, 1)).lines[0].speaker_text == ""


def test_same_dialogue_replaces_its_line():
    made = board(ok("일부", 1), ok("다음", 2), ok("최종", 1))
    assert texts(made) == ["최종", "다음"]


def test_retranslation_failure_keeps_translation():
    made = board(ok("번역", 1), failed(ErrorKind.FORMAT, 1))
    assert texts(made) == ["번역"] and made.status.is_error


def test_server_failures_share_one_line_and_turn_into_translation():
    made = board(ok("a", 1), failed(ErrorKind.UNAVAILABLE, 2), failed(ErrorKind.TIMEOUT, 3))
    assert texts(made) == ["a", FAILED_TEXT] and made.lines[-1].dialogue_id == 3
    made.apply(ok("c", 3))
    assert texts(made) == ["a", "c"]


def test_format_failures_get_a_line_each():
    made = board(failed(ErrorKind.FORMAT, 1), failed(ErrorKind.FORMAT, 2))
    assert texts(made) == [FAILED_TEXT, FAILED_TEXT]


def test_without_dialogue_number_same_source_or_failed_line_is_replaced():
    made = board(ok("하나", source="はい、そう。"), ok("둘", source="はい そう"))
    assert texts(made) == ["둘"]
    made.apply(ok("셋", source="いいえ"))
    made.apply(failed(ErrorKind.TIMEOUT, detail="10"))
    assert texts(made) == ["둘", "셋", FAILED_TEXT]
    made.apply(ok("넷", source="別"))
    assert texts(made) == ["둘", "셋", "넷"]


def test_punctuation_only_sources_are_compared_as_is():
    assert len(board(ok("a", source="……"), ok("b", source="！？")).lines) == 2


def test_status_priority():
    made = board()
    assert "준비됨" in made.status.text and "Shift+F9: 고쳐서" in made.status.text
    assert made.auto_text == "자동 번역 꺼짐" and board(auto_enabled=True).auto_text == "자동 번역 켜짐"
    steps = [
        (StatusUpdate(StatusKind.HOTKEY_ERROR, detail="F9"), "단축키 F9 를 등록할 수 없음"),
        (outcome(OutcomeKind.EMPTY, trigger=Trigger.MANUAL), "대사 없음"),
        (StatusUpdate(StatusKind.TRANSLATING), "번역 중"),
        (StatusUpdate(StatusKind.SERVER_ERROR, error_kind=ErrorKind.HTTP, detail="404"), "모델 서버 오류 (404)"),
        (StatusUpdate(StatusKind.CAPTURE_ERROR), "게임 화면을 받을 수 없음"),
        (StatusUpdate(StatusKind.PREPARING_MODEL), "모델 준비 중"),
        (StatusUpdate(StatusKind.SEARCHING_WINDOW), "게임 창을 찾는 중"),
    ]
    for message, expected in steps:
        made.apply(message)
        assert made.status.text.startswith(expected)
    for kind in (StatusKind.SEARCHING_WINDOW, StatusKind.PREPARING_MODEL, StatusKind.CAPTURE_ERROR):
        made.apply(StatusUpdate(kind, False))
    assert made.status.text == "모델 서버 오류 (404)"


def test_error_clears_on_success_empty_or_recovery():
    for message in (ok("a", 2), outcome(OutcomeKind.EMPTY), StatusUpdate(StatusKind.SERVER_ERROR, False)):
        made = board(failed(ErrorKind.TIMEOUT, 1, "10"))
        assert made.status.text == "모델 응답이 10초 안에 오지 않음"
        made.apply(message)
        assert not made.status.is_error
    made = board(failed(ErrorKind.FORMAT, 1), StatusUpdate(StatusKind.SERVER_ERROR, False))
    assert made.status.text == "번역 실패, 로그 확인"  # 서버 복구와 상관없는 오류는 남음


def test_hotkey_error_stays_after_success():
    made = board(StatusUpdate(StatusKind.HOTKEY_ERROR, detail="F9"), ok("a", 1))
    assert "등록할 수 없음" in made.status.text


def test_no_dialogue_only_for_hotkey_and_adds_no_line():
    assert "준비됨" in board(outcome(OutcomeKind.EMPTY)).status.text
    made = board(outcome(OutcomeKind.EMPTY, trigger=Trigger.MANUAL))
    assert made.status.text == "대사 없음" and made.lines == []
    made.apply(StatusUpdate(StatusKind.TRANSLATING))
    made.apply(ok("a", 1))
    assert "준비됨" in made.status.text


def test_unavailable_message_depends_on_server_place():
    local, remote = (board(failed(ErrorKind.UNAVAILABLE, 1), external_server=e) for e in (False, True))
    assert "자동으로 이어집니다" in local.status.text and local.external_text == ""
    assert "자동으로" not in remote.status.text and remote.external_text == "외부 서버 사용 중"


def test_queue_drains_in_order():
    messages = DisplayQueue()
    messages.show_status(StatusKind.TRANSLATING)
    messages.show_outcome(ok("a", 1))
    assert [type(m).__name__ for m in messages.drain()] == ["StatusUpdate", "TranslationOutcome"]
    assert messages.drain() == []


# ------------------------------------------------------------ U3


def improved(text, line_id, **values):
    return replace(ok(text), job=replace(ok(text).job, trigger=Trigger.IMPROVE), line_id=line_id, **values)


def test_new_status_priority():
    """U3 frontend-components.md 3장의 순서."""
    made = board(replace(improved("a", 1), unchanged=True))
    assert made.status.text.startswith("고칠 곳을 찾지 못함") and not made.status.is_error
    steps = [
        (StatusUpdate(StatusKind.STORAGE_ERROR), "번역 기록을 저장할 수 없음"),
        (StatusUpdate(StatusKind.CONFIG_ERROR, detail="settings.yaml 의 display.lines"),
         "설정 오류, 이전 값 사용 중: settings.yaml 의 display.lines"),
        (failed(ErrorKind.FORMAT, 1), "번역 실패"),
        (replace(failed(ErrorKind.FORMAT, 1), text_dropped=True), "용어집이 적용되지 않음"),
        (failed(ErrorKind.TIMEOUT, 1, "10"), "모델 응답이 10초"),
    ]  # fmt: skip
    for message, expected in steps:
        made.apply(message)
        assert made.status.text.startswith(expected) and made.status.is_error
    made.apply(replace(ok("a", 1), from_cache=True))
    assert made.status.text.startswith("용어집이 적용되지 않음")  # 캐시는 서버 상태를 알려 주지 않음
    made.apply(ok("a", 1))
    assert made.status.text.startswith("설정 오류")
    made.apply(StatusUpdate(StatusKind.CONFIG_ERROR, False))
    made.apply(StatusUpdate(StatusKind.STORAGE_ERROR, False))
    assert made.status.text.startswith("준비됨")


def test_nothing_to_fix_clears_when_next_work_starts():
    made = board(improved("a", 1, unchanged=True), StatusUpdate(StatusKind.TRANSLATING))
    assert made.status.text == "번역 중"
    made.apply(ok("b", 2))
    assert "준비됨" in made.status.text


def test_improvement_replaces_only_its_own_line():
    made = board(replace(ok("하나", 1), line_id=1), replace(ok("둘", 2), line_id=2), improved("하나!", 1))
    assert texts(made) == ["하나!", "둘"] and made.lines[0].dialogue_id == 1
    for message in (improved("없음", 9), improved("x", 2, unchanged=True)):
        made.apply(message)
    assert texts(made) == ["하나!", "둘"]
    made.apply(replace(improved("", 2), kind=OutcomeKind.FAILED, result=None, error_kind=ErrorKind.TIMEOUT))
    assert texts(made) == ["하나!", "둘"] and made.status.is_error


def test_options_and_source_toggle():
    made = board(*(ok(str(n), n) for n in range(5)))
    made.apply(OptionsUpdate({"lines": 2, "auto_enabled": True}))
    assert texts(made) == ["3", "4"] and made.auto_text == "자동 번역 켜짐"
    made.apply(OptionsUpdate({"lines": 4}))
    assert texts(made) == ["3", "4"]  # 지워진 줄은 되살리지 않음
    for expected in (True, False):
        made.apply(ToggleSource())
        assert made.options.show_source is expected
