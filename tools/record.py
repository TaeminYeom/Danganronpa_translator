"""녹화 도구: 앱을 그대로 띄우고 캡처한 화면을 함께 저장한다 (흐름 5, BR-U1-70 ~ 74).

사용법 (프로젝트 루트에서)::

    .venv\\Scripts\\python.exe tools/record.py --profile sdr2 --note "오토 모드"

번역 창을 닫으면 녹화가 끝난다. 결과: data/recordings/<날짜시각>/ (저장소에 올리지 않음)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screen_translator.app import launch  # noqa: E402
from screen_translator.config.models import Profile, Settings  # noqa: E402
from tools.recording.writer import RecordingWriter, recorded_boxes  # noqa: E402


def _note(text: str) -> str:
    if not text.strip():
        raise argparse.ArgumentTypeError("상황을 적어 주세요 (예: 오토 모드)")
    return text.strip()


def summary(writer: RecordingWriter) -> str:
    minutes, seconds = divmod(round(writer.duration_s), 60)
    lines = [
        f"녹화 저장: {writer.folder}",
        f"  길이 {minutes}분 {seconds}초, 화면 {writer.frames}장, 용량 {writer.bytes / 1024**3:.2f}GB, "
        f"단축키 {writer.hotkeys}번, 저장하지 못한 화면 {writer.dropped}장",
    ]
    if writer.stopped_reason:
        lines.append(f"  도중에 녹화를 멈춤: {writer.stopped_reason}")
    if not writer.frames:
        lines.append("  저장된 화면이 없습니다. 게임이 켜져 있었는지 확인해 주세요")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, *, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="게임 화면을 번역하면서 녹화합니다")
    parser.add_argument("--profile", help="게임 프로필 이름 (예: sdr2)")
    parser.add_argument("--note", type=_note, required=True, help='녹화하는 상황 (예: "오토 모드")')
    args = parser.parse_args(argv)
    writers: list[RecordingWriter] = []

    def observers(settings: Settings, profile: Profile) -> tuple[RecordingWriter, ...]:
        writer = RecordingWriter(
            root / "data" / "recordings" / datetime.now().strftime("%Y%m%d-%H%M%S"),
            boxes=recorded_boxes(profile),
            info={
                "profile": args.profile,
                "note": args.note,
                "interval_s": settings.capture.interval_s,
                "base_size": list(profile.capture_target.base_size),
            },
            on_stopped=lambda reason: print(f"녹화를 멈췄습니다 ({reason}). 번역은 계속됩니다", flush=True),
        )
        writers.append(writer)
        print(f"녹화 중: {args.note}", flush=True)
        return (writer,)

    try:
        return launch(args.profile, root=root, observers=observers)
    finally:
        for writer in writers:
            if not writer.close():
                print("녹화 저장이 시간 안에 끝나지 않았습니다", file=sys.stderr)
            print(summary(writer))


if __name__ == "__main__":
    sys.exit(main())
