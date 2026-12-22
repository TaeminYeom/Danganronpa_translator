"""번역 기록 확인 도구: 3초 이내에 번역한 비율을 보고, 텍스트 기록을 DB 에서 다시 만든다 (BR-U3-43, 44, NFR-U3-07).

앱을 켠 채로 써도 된다. 사용법 (프로젝트 루트에서)::

    .venv\\Scripts\\python.exe tools/show_records.py --profile sdr2                      # 전체 기록
    .venv\\Scripts\\python.exe tools/show_records.py --profile sdr2 --since 2026-12-22   # 이 날짜부터
    .venv\\Scripts\\python.exe tools/show_records.py --profile sdr2 --rebuild-text       # 텍스트 다시 만들기 (앱을 끄고)

종료 코드: 0 끝남, 1 기록 없음, 2 읽거나 쓸 수 없음
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound  # noqa: E402
from screen_translator.glossary.loader import open_glossary  # noqa: E402
from screen_translator.single_instance import SingleInstance  # noqa: E402
from screen_translator.storage.records import DIALOGUE, TRIGGER_NAMES, WITHIN_S, LatencyStats  # noqa: E402
from screen_translator.storage.store import TranslationStore, latency  # noqa: E402
from screen_translator.storage.text_files import TextFiles  # noqa: E402

DONE, EMPTY, FAILED = 0, 1, 2


def describe(trigger: str, stats: LatencyStats) -> str:
    left_out = [("저장된 번역", stats.cached), ("서버를 기다림", stats.waited), ("실패", stats.failed)]
    notes = ", ".join(f"{name} {count}" for name, count in left_out if count)
    tail = f"  (뺀 것: {notes})" if notes else ""
    if not stats.count:
        return f"{TRIGGER_NAMES[trigger]}: 잴 수 있는 번역 없음{tail}"
    return (
        f"{TRIGGER_NAMES[trigger]}: {WITHIN_S:g}초 이내 {stats.ratio:.1%} ({stats.within}/{stats.count}), "
        f"중앙값 {stats.median_s:.2f}초, 최대 {stats.max_s:.2f}초{tail}"
    )


def rebuild(store: TranslationStore, profile: str, root: Path, instance: SingleInstance) -> int:
    """기록과 용어집 후보의 텍스트를 다시 만든다. 후보에서 용어집에 이미 있는 말은 뺀다."""
    data = root / "data"
    try:
        _, loaded = ConfigStore(root / "config" / "settings.yaml", root / "profiles").load(profile)
        glossary, _ = open_glossary(root / "profiles" / profile, loaded.glossary_path)
    except (ConfigError, ProfileNotFound) as exc:
        print(exc, file=sys.stderr)
        return FAILED
    if not instance.acquire():  # 앱이 같은 파일에 덧붙이는 중일 수 있다
        print("앱이나 녹화 도구가 켜져 있습니다. 닫고 다시 실행해 주세요", file=sys.stderr)
        return FAILED
    try:
        texts = TextFiles(data)
        count = texts.rebuild(store.records(profile))
        candidates = store.candidates(profile)
        left = texts.write_candidates(profile, candidates, glossary) if candidates else 0
    finally:
        instance.release()
    if not count:
        print(f"'{profile}' 의 기록이 없습니다")
        return EMPTY
    print(f"텍스트 기록 {count}개를 다시 만들었습니다: {data / 'records' / profile}")
    print(f"용어집 후보 {left}개: {texts.candidate_path(profile)}" if candidates else "용어집 후보는 없습니다")
    print("내용이 달라진 이전 파일은 .bak 번호를 붙여 남겨 두었습니다")
    return DONE


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path = ROOT,
    make_instance: Callable[[], SingleInstance] = SingleInstance,
) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="번역에 걸린 시간을 봅니다")
    parser.add_argument("--profile", required=True, help="프로필 이름 (예: sdr2)")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--since", type=datetime.fromisoformat, metavar="날짜", help="이 날짜 (시각) 부터, 예: 2026-12-22")
    choice.add_argument("--rebuild-text", action="store_true", help="data/records/ 와 후보의 텍스트를 DB 에서 다시 만듦")
    args = parser.parse_args(argv)

    path = root / "data" / "translations.db"
    if not path.is_file():
        print(f"번역 기록이 아직 없습니다: {path}")
        return EMPTY
    try:
        with closing(TranslationStore.open_to_read(path)) as store:
            if args.rebuild_text:
                return rebuild(store, args.profile, root, make_instance())
            records = list(store.records(args.profile, args.since))
    except (sqlite3.Error, OSError) as exc:
        print(f"번역 기록을 읽거나 쓸 수 없습니다: {exc}", file=sys.stderr)
        return FAILED
    if not records:
        print(f"'{args.profile}' 의 기록이 없습니다" + (f" ({args.since:%Y-%m-%d %H:%M} 부터)" if args.since else ""))
        return EMPTY
    # 3초 목표는 대사에만 적용하므로 나눠 보여 준다 (BR-U4-43)
    for title, group in (
        ("대사", [r for r in records if r.screen_type == DIALOGUE]),
        ("메뉴 · 아이템 · 증거품", [r for r in records if r.screen_type != DIALOGUE]),
    ):
        if group:
            print(f"[{title}]")
        for trigger, stats in latency(group).items():
            print(describe(trigger, stats))
    return DONE


if __name__ == "__main__":
    sys.exit(main())
