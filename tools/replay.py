"""재생 시험 도구: 녹화를 앱과 같은 판정 코드에 넣고 완료 기준 4개를 센다 (BR-U1-76, AC-07-7).

게임과 모델은 필요 없다. 사용법 (프로젝트 루트에서)::

    .venv\\Scripts\\python.exe tools/replay.py                                  # data/recordings/ 전부
    .venv\\Scripts\\python.exe tools/replay.py data/recordings/20261222-140000  # 하나만

정답 파일: 녹화 폴더의 answers.yaml (시각은 녹화 시작부터의 초)::

    confirmed_by_user: false
    dialogues:
      - {appeared_at: 1.2, completed_at: 2.4, ended_at: 5.0, mode: normal, note: "..."}
      - {appeared_at: 5.0, completed_at: 5.9, ended_at: 8.1, mode: auto, same_as_previous: true}
    non_dialogue_ranges:
      - [8.1, 20.0]
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screen_translator.capture.source import LatestFrame  # noqa: E402
from screen_translator.config.models import DialogueScreenSpec  # noqa: E402
from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound  # noqa: E402
from screen_translator.pipeline.capture_stage import CaptureStage  # noqa: E402
from screen_translator.pipeline.slots import JobSlots  # noqa: E402
from tools.recording.reader import RecordingError, RecordingReader  # noqa: E402

RECORDINGS = ROOT / "data" / "recordings"
ANSWERS = "answers.yaml"
EPS = 0.001  # 저장할 때 반올림한 시각의 차이
MIN_COMPLETE_FRAMES = 2


class AnswerError(Exception):
    """정답 파일의 형식이 맞지 않음."""


@dataclass(frozen=True)
class ExpectedDialogue:
    appeared_at: float
    completed_at: float
    ended_at: float
    mode: str = "normal"  # normal · auto
    same_as_previous: bool = False  # 앞 대사와 글자가 같음: 다시 요청하지 않는 것이 맞음 (BR-U1-20)
    note: str = ""

    def __str__(self) -> str:
        return f"{self.appeared_at:.2f} ~ {self.ended_at:.2f}초 {self.note}".rstrip()


@dataclass(frozen=True)
class AnswerSheet:
    confirmed_by_user: bool
    dialogues: list[ExpectedDialogue]
    non_dialogue_ranges: list[tuple[float, float]]


@dataclass(frozen=True)
class AutoRequest:
    frame_no: int
    captured_at: float
    completed_at: float
    dialogue_id: int

    def __str__(self) -> str:
        return f"화면 {self.frame_no} ({self.captured_at:.2f}초)"


@dataclass
class ReplayReport:
    """완료 기준 4개 (business-rules.md 7장). 모두 비어 있어야 통과."""

    missed: list[ExpectedDialogue] = field(default_factory=list)
    repeated: list[AutoRequest] = field(default_factory=list)
    non_dialogue: list[AutoRequest] = field(default_factory=list)
    too_early: list[AutoRequest] = field(default_factory=list)
    unanswered: list[AutoRequest] = field(default_factory=list)  # 정답에 없는 구간의 요청 → 정답을 보완해야 함
    counted: int = 0
    excluded: int = 0  # 빠진 화면이 있어 세지 않은 대사
    too_short: int = 0  # 완성된 화면이 2장 미만인 대사

    @property
    def criteria(self) -> list[tuple[str, list]]:
        return [
            ("다 나타난 대사를 놓침", self.missed),
            ("같은 대사를 두 번 이상 요청", self.repeated),
            ("대사가 아닌 화면을 번역", self.non_dialogue),
            ("완성을 확인하기 전에 요청", self.too_early),
        ]

    @property
    def passed(self) -> bool:
        return not any(found for _, found in self.criteria) and not self.unanswered and self.counted > 0


# ------------------------------------------------------------------ 정답


def load_answers(path: Path) -> AnswerSheet:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        dialogues = [ExpectedDialogue(**item) for item in raw["dialogues"] or []]
        ranges = [(float(a), float(b)) for a, b in raw.get("non_dialogue_ranges") or []]
        sheet = AnswerSheet(raw["confirmed_by_user"] is True, dialogues, ranges)
        spans = sorted([(d.appeared_at, d.ended_at) for d in dialogues] + ranges)
        for d in dialogues:
            if not d.appeared_at <= d.completed_at <= d.ended_at:
                raise ValueError(f"시각 순서가 맞지 않음: {d}")
            if d.mode not in ("normal", "auto"):
                raise ValueError(f"mode 는 normal 또는 auto: {d}")
        for (_, end), (start, _) in zip(spans, spans[1:]):
            if start < end - EPS:
                raise ValueError(f"구간이 겹침: {start:.2f}초")
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise AnswerError(f"{path}: {exc}") from exc
    return sheet


# ------------------------------------------------------------------ 재생


def replay(reader: RecordingReader, spec: DialogueScreenSpec) -> tuple[list[AutoRequest], list[float]]:
    """앱의 화면 1장 처리를 그대로 부른다. 단축키는 넣지 않아 자동 요청만 나온다.

    돌려주는 값: 자동 요청, 화면마다 판정에 걸린 시간 (초).
    """
    slots = JobSlots()
    stage = CaptureStage(_NoSource(), slots, spec=spec, auto=True)
    requests: list[AutoRequest] = []
    spent: list[float] = []
    for frame in reader.frames():
        start = time.perf_counter()
        stage.process_frame(frame)
        spent.append(time.perf_counter() - start)
        job = slots.take(0)  # 바로 꺼내므로 대기 중에 밀리는 일이 없음
        if job is not None:
            assert job.dialogue_id is not None
            requests.append(AutoRequest(job.frame.no, job.frame.captured_at, job.started_at, job.dialogue_id))
    return requests, spent


class _NoSource(LatestFrame):
    """재생에서는 화면을 직접 넣으므로 쓰지 않는다."""

    def tick(self) -> None: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


def evaluate(
    requests: Sequence[AutoRequest], answers: AnswerSheet, frame_times: Sequence[float], dropped: Sequence[float] = ()
) -> ReplayReport:
    report = ReplayReport()
    left = list(requests)

    def take(start: float, end: float) -> list[AutoRequest]:
        found = [r for r in left if start - EPS <= r.captured_at < end - EPS]
        for r in found:
            left.remove(r)
        return found

    for expected in answers.dialogues:
        found = take(expected.appeared_at, expected.ended_at)
        if any(expected.appeared_at - EPS <= t < expected.ended_at for t in dropped):
            report.excluded += 1  # BR-U1-72
            continue
        complete_frames = sum(expected.completed_at - EPS <= t < expected.ended_at - EPS for t in frame_times)
        if complete_frames < MIN_COMPLETE_FRAMES:
            report.too_short += 1
            report.too_early.extend(found)
            continue
        report.counted += 1
        report.too_early += [r for r in found if r.captured_at < expected.completed_at - EPS]
        report.repeated += found if expected.same_as_previous else found[1:]
        if not found and not expected.same_as_previous:
            report.missed.append(expected)
    for start, end in answers.non_dialogue_ranges:
        report.non_dialogue += take(start, end)
    report.unanswered = left
    return report


# ------------------------------------------------------------------ 실행


def run(folder: Path, root: Path = ROOT) -> bool | None:
    """녹화 1개를 재생하고 결과를 출력한다. 통과 True, 실패 False, 판정할 수 없음 None."""
    reader = RecordingReader(folder)
    _, profile = ConfigStore(root / "config" / "settings.yaml", root / "profiles").load(reader.meta["profile"])
    print(f"\n{folder.name}: {reader.meta['note']}")
    requests, spent = replay(reader, profile.dialogue_screen)
    if spent:
        print(f"  화면 {len(spent)}장, 자동 요청 {len(requests)}건, 판정 시간 중앙값 {statistics.median(spent) * 1000:.1f}ms")
    path = folder / ANSWERS
    if not path.exists():
        print(f"  정답 파일 ({ANSWERS}) 이 없어 판정하지 않음")
        return None
    answers = load_answers(path)
    report = evaluate(requests, answers, reader.frame_times, reader.dropped)
    print(f"  정답 대사 {report.counted}개 (누락 화면 {report.excluded}개, 완성 화면 2장 미만 {report.too_short}개 제외)")
    for name, found in report.criteria:
        print(f"  {'✅' if not found else '❌'} {name}: {len(found)}건")
        for item in found:
            print(f"      {item}")
    if report.unanswered:
        print(f"  ⚠️ 정답에 없는 구간의 요청: {len(report.unanswered)}건 (정답 보완 필요)")
        for item in report.unanswered:
            print(f"      {item}")
    if not answers.confirmed_by_user:
        print("  ⚠️ 사용자가 확인하지 않은 정답이라 참고용")
        return None
    return report.passed


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="녹화로 자동 인식을 시험합니다")
    parser.add_argument("folders", nargs="*", type=Path, help="녹화 폴더 (없으면 data/recordings/ 전부)")
    args = parser.parse_args(argv)
    folders: list[Any] = args.folders or sorted(p.parent for p in RECORDINGS.glob("*/meta.json"))
    if not folders:
        print(f"녹화가 없어 건너뜀 ({RECORDINGS})")
        return 0
    results = []
    for folder in folders:
        try:
            results.append(run(folder))
        except (RecordingError, AnswerError, ConfigError, ProfileNotFound) as exc:
            print(exc, file=sys.stderr)
            results.append(False)
    return 1 if False in results else 0


if __name__ == "__main__":
    sys.exit(main())
