"""재생 시험 도구 (AC-07-7, BR-U1-72, 76) 와 실제 녹화 확인 (NFR-U1-21)."""

from __future__ import annotations

from pathlib import Path

import pytest

from screen_translator.capture.source import Frame
from tests.screens import HEIGHT, PROFILE, SPEC, WIDTH, screen
from tools import replay as tool
from tools.recording.reader import RecordingReader
from tools.recording.writer import RecordingWriter, recorded_boxes
from tools.replay import AnswerError, AnswerSheet, AutoRequest, ExpectedDialogue, evaluate, load_answers, replay

ROOT = Path(__file__).resolve().parent.parent
NORMAL = ExpectedDialogue(1.0, 2.0, 4.0)


def request(at, frame_no=1):
    return AutoRequest(frame_no, at, at, 1)


def judge(requests, dialogues=(NORMAL,), ranges=(), times=None, dropped=()):
    times = times if times is not None else [n / 10 for n in range(100)]
    return evaluate(requests, AnswerSheet(True, list(dialogues), list(ranges)), times, dropped)


def counts(report):
    return [len(found) for _, found in report.criteria]


@pytest.mark.parametrize(
    "requests, expected",
    [
        ([request(2.1)], [0, 0, 0, 0]),
        ([], [1, 0, 0, 0]),
        ([request(2.1), request(3.0)], [0, 1, 0, 0]),
        ([request(1.5)], [0, 0, 0, 1]),
        ([request(1.5), request(2.1)], [0, 1, 0, 1]),
        ([request(2.1), request(5.5)], [0, 0, 1, 0]),
    ],
)
def test_four_criteria(requests, expected):
    report = judge(requests, ranges=[(5.0, 6.0)])
    assert counts(report) == expected and report.passed == (sum(expected) == 0)


def test_dialogue_without_a_complete_frame_is_not_missed():
    assert counts(judge([], times=[1.0, 1.9, 4.0])) == [0, 0, 0, 0]


def test_single_complete_frame_is_not_a_target_but_two_frames_are():
    report = judge([], times=[1.9, 2.0, 4.0])
    assert report.too_short == 1 and report.counted == 0 and not report.missed
    assert counts(judge([request(2.0)], times=[1.9, 2.0, 4.0])) == [0, 0, 0, 1]
    assert counts(judge([], times=[1.9, 2.0, 2.1, 4.0])) == [1, 0, 0, 0]


def test_repeated_same_dialogue_should_not_be_requested():
    again = ExpectedDialogue(4.0, 4.5, 6.0, same_as_previous=True)
    assert counts(judge([request(2.1)], [NORMAL, again])) == [0, 0, 0, 0]
    assert counts(judge([request(2.1), request(4.6)], [NORMAL, again])) == [0, 1, 0, 0]


def test_dialogue_with_dropped_frames_is_excluded():
    report = judge([], dropped=[2.5])
    assert counts(report) == [0, 0, 0, 0] and report.excluded == 1 and report.counted == 0
    assert not report.passed  # 셀 대사가 없으면 통과가 아님


def test_request_outside_the_answers_is_reported():
    report = judge([request(2.1), request(8.0)])
    assert len(report.unanswered) == 1 and not report.passed


@pytest.mark.parametrize(
    "body, message",
    [
        ("dialogues: []", "confirmed_by_user"),
        ("confirmed_by_user: true\ndialogues: [{appeared_at: 3, completed_at: 2, ended_at: 4}]", "순서"),
        (
            "confirmed_by_user: true\nnon_dialogue_ranges: [[1, 3]]\n"
            "dialogues: [{appeared_at: 2, completed_at: 3, ended_at: 4}]",
            "겹침",
        ),
        ("confirmed_by_user: true\ndialogues: [{appeared_at: 1}]", "completed_at"),
    ],
)
def test_wrong_answer_file(tmp_path, body, message):
    path = tmp_path / "answers.yaml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(AnswerError, match=message):
        load_answers(path)


ANSWERS = """\
confirmed_by_user: {confirmed}
dialogues:
  - {{appeared_at: 0.0, completed_at: 0.2, ended_at: 0.5}}
  - {{appeared_at: 0.5, completed_at: 0.7, ended_at: 1.0}}
non_dialogue_ranges:
  - [1.0, 1.3]
"""


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    """합성 화면 13장: 대사 2개 (둘째는 앞 아이콘이 남음) + 표시 없는 화면."""
    screens = [screen("HE"), screen("HELL")] + [screen("HELLO", icon=True)] * 3
    screens += [screen("NE", icon=True), screen("NEXT")] + [screen("NEXT ONE", icon=True)] * 3
    screens += [screen("MENU")] * 3
    folder = tmp_path_factory.mktemp("rec") / "20261222-000000"
    writer = RecordingWriter(
        folder,
        boxes=recorded_boxes(PROFILE),
        info={"profile": "sdr2", "note": "합성", "base_size": [WIDTH, HEIGHT]},
        free_bytes=lambda path: 10**12,
        clock=lambda: 0.0,
    )
    for no, image in enumerate(screens):
        writer.on_frame(Frame(no, image, no * 0.1))
    writer.on_hotkey(0.35)  # 단축키는 재생에 영향을 주지 않음
    assert writer.close(10)
    return folder


def test_replay_uses_the_app_code_on_saved_frames(recording):
    requests, spent = replay(RecordingReader(recording), SPEC)
    assert [(r.frame_no, r.completed_at) for r in requests] == [(3, 0.2), (8, 0.7)]
    assert len(spent) == 13


def test_report_and_exit_code(recording, capsys):
    assert tool.main([str(recording)]) == 0  # 정답이 없으면 실패로 보지 않음
    assert "정답 파일" in capsys.readouterr().out
    path = recording / "answers.yaml"
    path.write_text(ANSWERS.format(confirmed="false"), encoding="utf-8")
    assert tool.run(recording) is None and "참고용" in capsys.readouterr().out
    path.write_text(ANSWERS.format(confirmed="true"), encoding="utf-8")
    assert tool.main([str(recording)]) == 0 and capsys.readouterr().out.count("✅") == 4
    path.write_text(ANSWERS.format(confirmed="true").replace("completed_at: 0.7", "completed_at: 0.9"), encoding="utf-8")
    assert tool.main([str(recording)]) == 1 and "❌ 완성을 확인하기 전에 요청: 1건" in capsys.readouterr().out


def test_no_recordings_is_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tool, "RECORDINGS", tmp_path)
    assert tool.main([]) == 0 and "건너뜀" in capsys.readouterr().out


def _confirmed():
    for path in sorted(tool.RECORDINGS.glob("*/answers.yaml")):
        if load_answers(path).confirmed_by_user:
            yield path.parent


@pytest.mark.parametrize("folder", list(_confirmed()) or [None], ids=lambda f: f.name if f else "없음")
def test_real_recordings(folder):
    if folder is None:
        pytest.skip("사용자가 확인한 녹화 정답이 없음 (data/recordings/)")
    assert tool.run(folder)
