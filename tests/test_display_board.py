"""DisplayBoard 시험 (AC-05-1, AC-05-2, BR-U1-49 ~ 57)."""

from __future__ import annotations

import pytest

from screen_translator.capture.source import Frame
from screen_translator.display.board import FAILED_TEXT, DisplayBoard, DisplayOptions
from screen_translator.display.messages import DisplayQueue, StatusKind, StatusUpdate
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
    assert "준비됨" in made.status.text and "F9" in made.status.text and "꺼짐" in made.status.text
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
