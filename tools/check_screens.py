"""화면 확인 도구: 저장된 화면이 프로필의 정의대로 가려지는지 보고, 번역을 미리 본다 (NFR-U4-10 ~ 12, 23).

게임은 필요 없다. 프로필의 `panels` 를 더하거나 고친 뒤에 쓴다. 사용법 (프로젝트 루트에서)::

    .venv\\Scripts\\python.exe tools/check_screens.py --profile sdr2                # 화면 가리기
    .venv\\Scripts\\python.exe tools/check_screens.py --profile sdr2 --translate    # 번역까지 (모델 서버 필요)
    .venv\\Scripts\\python.exe tools/check_screens.py --profile sdr2 --color test/data_4k/a.png 0.05 0.085 0.3 0.05
                                                     # 이 자리 (x y 너비 높이) 의 색. 새 정의를 적을 때 씀

새 화면은 `test/data_4k/` 에 넣고 `manifest.yaml` 에 적는다. `screen` 에 프로필의 화면 이름을 적으면 그 이름으로 가려지는지 본다.

종료 코드: 0 문제없음, 1 잘못 가렸거나 기준 미달, 2 확인하지 못함
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from screen_translator.capture.source import Frame  # noqa: E402
from screen_translator.config.models import ColorMark, Profile, ReviewSettings  # noqa: E402
from screen_translator.config.runtime import RuntimeConfig  # noqa: E402
from screen_translator.config.secrets import MissingApiKey  # noqa: E402
from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound  # noqa: E402
from screen_translator.glossary.loader import open_glossary  # noqa: E402
from screen_translator.handlers.image_ops import RegionError, RegionSpec  # noqa: E402
from screen_translator.pipeline.jobs import OutcomeKind, TranslationJob, TranslationOutcome, Trigger  # noqa: E402
from screen_translator.pipeline.translate_job import JobTranslator, RequestSetup  # noqa: E402
from screen_translator.recognition.classifier import DIALOGUE, UNKNOWN  # noqa: E402
from screen_translator.recognition.evidence import ScreenEvidenceReader, cut  # noqa: E402
from screen_translator.recognition.panels import PanelReader, color_ratio  # noqa: E402
from screen_translator.review.reviewer import check_rules  # noqa: E402
from screen_translator.storage.store import TranslationStore  # noqa: E402
from screen_translator.translation.context import ContextMemory  # noqa: E402
from screen_translator.translation.model_client import (  # noqa: E402
    EndpointConfig,
    ModelError,
    ModelGenerationError,
    OpenAICompatibleClient,
)
from tools.check_glossary import (  # noqa: E402
    FAIL_COUNT,
    NOT_CHECKED,
    OK,
    PROBLEM,
    RETRIES,
    SAMPLE_FOLDERS,
    CannotCheck,
    open_client,
    read_screen,
)

LIMIT_S = 3.0  # NFR-U4-01


@dataclass(frozen=True)
class SavedScreen:
    path: Path
    screen_type: str
    screen: str  # 프로필의 화면 이름. 등록하지 않은 화면은 빈 값


def load_screens(root: Path, folders: Sequence[str] = SAMPLE_FOLDERS) -> tuple[list[SavedScreen], int]:
    """목록에 있는 화면과, 이미지 파일이 없어 뺀 수."""
    found, missing = [], 0
    for folder in (root / name for name in folders):
        manifest = folder / "manifest.yaml"
        if not manifest.is_file():
            continue
        for item in (yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}).get("images") or []:
            if (folder / item["file"]).is_file():
                found.append(SavedScreen(folder / item["file"], item["screen_type"], item.get("screen") or ""))
            else:
                missing += 1
    return found, missing


def show_color(profile: Profile, path: Path, numbers: Sequence[float]) -> int:
    """특징으로 쓸 자리의 색과, 그 색이 차지하는 비율."""
    area = RegionSpec("자리", *numbers)
    try:
        image = read_screen(path, profile.capture_target.base_size)
        part = cut(image, area)
    except (OSError, RegionError) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED
    color = tuple(int(c) for c in np.median(part.reshape(-1, 3), axis=0))
    ratio = color_ratio(image, ColorMark(area, color))
    x, y, width, height = numbers
    print(f"- {{x: {x:g}, y: {y:g}, width: {width:g}, height: {height:g}, color: [{', '.join(map(str, color))}]}}")
    enough = ratio >= ColorMark.min_ratio
    print(f"이 색의 비율 {ratio:.1%}: " + ("특징으로 쓸 수 있음" if enough else "한 가지 색이 아니어서 특징으로 쓰기 어려움"))
    return OK if enough else PROBLEM


def check_kinds(profile: Profile, screens: Sequence[SavedScreen], images: dict[Path, np.ndarray]) -> bool:
    """정의한 화면을 모두 알아보고, 다른 화면을 그 화면으로 보지 않는가 (NFR-U4-10)."""
    reader, wrong, registered = PanelReader(profile.panels), 0, 0
    for item in screens:
        spec = reader.find(images[item.path])
        name = spec.name if spec else ""
        registered += bool(item.screen)
        if name != item.screen:
            wrong += 1
            print(f"  ❌ {item.path.name}: 정답 '{item.screen or '등록 안 함'}', 판정 '{name or '등록 안 함'}'")
        elif name:
            empty = not PanelReader.shape(images[item.path], spec).text_pixels
            wrong += empty
            print(f"  {'❌ 글자 영역에서 글자를 찾지 못함' if empty else '✅'} {item.path.name}: {name}")
    unseen = [spec.name for spec in profile.panels if spec.name not in {s.screen for s in screens}]
    print(f"{'❌' if wrong else '✅'} 화면 {len(screens)}장 (등록한 화면 {registered}장) 가운데 {wrong}장을 잘못 가림")
    if unseen:
        print(f"저장된 화면이 없어 확인하지 못한 정의: {', '.join(unseen)}")
    return not wrong


class ScreenChecker:
    """앱과 같은 코드로 대사가 아닌 화면을 번역한다."""

    def __init__(self, config: RuntimeConfig, client: Any) -> None:
        self._config = replace(config, settings=replace(config.settings, review=ReviewSettings(enabled=False)))
        self._client = client
        self._setup = RequestSetup(self._config)
        # 저장된 번역을 찾지도 쓰지도 않는다. 파일을 열지 않는다
        self._translator = JobTranslator(client, TranslationStore(Path("unused")), ContextMemory(0))
        self._panels = {spec.name: spec for spec in config.profile.panels}

    def prepare(self) -> None:
        limit_s = self._config.settings.server.prepare_timeout_s
        try:
            self._client.chat(self._setup.warm_up_messages(), self._config.options, timeout_s=limit_s)
        except ModelGenerationError:
            pass
        except ModelError as exc:
            raise CannotCheck(f"모델 서버에 요청하지 못함: {exc}") from exc

    def _attempt(self, image: np.ndarray, panel: str) -> tuple[TranslationOutcome, float]:
        kind = self._panels[panel].type if panel else UNKNOWN
        job = TranslationJob(1, Trigger.MANUAL, Frame(1, image, 0.0), 0.0, screen_type=kind, on_dialogue=False, panel=panel)
        start = time.perf_counter()
        outcome = self._translator.translate(job, self._setup).outcome
        if outcome.error_kind is not None and outcome.error_kind.is_server:
            raise CannotCheck(f"모델 서버에 요청하지 못함: {outcome.error_kind.value} {outcome.error_detail}")
        if outcome.text_dropped:
            raise CannotCheck("서버가 용어집을 읽지 않음: 서버의 문맥 한도 (OLLAMA_CONTEXT_LENGTH) 를 확인해 주세요")
        return outcome, time.perf_counter() - start

    def _problems(self, outcome: TranslationOutcome, spent: float, dialogue: bool) -> list[str]:
        if outcome.kind is not OutcomeKind.OK or outcome.result is None:
            return ["번역 실패"]
        problems = list(check_rules(outcome.result, self._config.glossary))
        if (outcome.screen_type == DIALOGUE) != dialogue:
            problems.append(f"종류를 {outcome.screen_type} (으)로 봄")
        if spent > LIMIT_S:
            problems.append(f"{LIMIT_S:g}초를 넘음")
        return problems

    def check(self, item: SavedScreen, image: np.ndarray, panel: str) -> bool:
        dialogue = item.screen_type == DIALOGUE
        outcome, spent = self._attempt(image, panel)
        problems = self._problems(outcome, spent, dialogue)
        result = outcome.result
        text = " / ".join(result.translation.splitlines()) if result else "(없음)"
        speaker = f"{result.speaker_translation or '화자 없음'}: " if result and dialogue else ""
        print(f"{item.path.name}  {spent:.2f}초 [{panel or outcome.screen_type}] {speaker}{text}")
        if not problems:
            return True
        again = [self._problems(*self._attempt(image, panel), dialogue) for _ in range(RETRIES)]
        wrong = sum(map(bool, again))
        print(f"    ⚠️ {'; '.join(problems)} → 다시 {RETRIES}번 번역해 {wrong}번 틀림")
        return wrong < FAIL_COUNT


def check_translations(checker: ScreenChecker, profile: Profile, screens: Sequence[SavedScreen], images) -> bool:
    checker.prepare()
    others = [s for s in screens if s.screen_type != DIALOGUE]
    box = profile.dialogue_screen
    # 대사창형은 이름 띠로 알아보므로 모델에 종류를 묻는 일이 없다 (BR-U4-22)
    plain = [
        s for s in screens
        if s.screen_type == DIALOGUE and not ScreenEvidenceReader(box).name_box_visible(images[s.path])
    ]  # fmt: skip
    print("\n[등록한 화면]")
    results = [checker.check(s, images[s.path], s.screen) for s in others if s.screen]
    print("\n[모르는 화면으로 번역] 모델이 종류를 가림")
    results += [checker.check(s, images[s.path], "") for s in (*others, *plain)]
    print(f"\n{'✅ 합격' if all(results) else '❌ 미달'}: 번역 {len(results)}번 가운데 {results.count(False)}번 기준 미달")
    return all(results)


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path = ROOT,
    make_client: Callable[[EndpointConfig], Any] = OpenAICompatibleClient,
) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="저장된 화면으로 화면 정의와 번역을 확인합니다")
    parser.add_argument("--profile", required=True, help="프로필 이름 (예: sdr2)")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--translate", action="store_true", help="대사가 아닌 화면을 번역해 확인 (모델 서버 필요)")
    choice.add_argument("--color", nargs=5, metavar=("파일", "x", "y", "너비", "높이"), help="화면의 한 자리의 색을 봄")
    args = parser.parse_args(argv)

    try:
        settings, profile = ConfigStore(root / "config" / "settings.yaml", root / "profiles").load(args.profile)
        if args.color:
            try:
                numbers = [float(n) for n in args.color[1:]]
            except ValueError:
                parser.error("자리는 0 ~ 1 의 숫자 4개여야 합니다")
            return show_color(profile, root / args.color[0], numbers)
        glossary, _ = open_glossary(root / "profiles" / args.profile, profile.glossary_path)
    except (ConfigError, ProfileNotFound) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED

    screens, missing = load_screens(root)
    if not screens:
        print(f"저장된 화면이 없어 확인하지 못함 ({', '.join(SAMPLE_FOLDERS)})", file=sys.stderr)
        return NOT_CHECKED
    if missing:
        print(f"이미지 파일이 없는 화면 {missing}장은 건너뜁니다")
    unknown = {s.screen for s in screens if s.screen} - {spec.name for spec in profile.panels}
    if unknown:
        print(f"목록의 screen 이 프로필에 없음: {', '.join(sorted(unknown))}", file=sys.stderr)
        return PROBLEM
    images = {s.path: read_screen(s.path, profile.capture_target.base_size) for s in screens}
    passed = check_kinds(profile, screens, images)
    if not args.translate or not passed:
        return OK if passed else PROBLEM
    try:
        client = open_client(root, settings, make_client)
        checker = ScreenChecker(RuntimeConfig(args.profile, settings, profile, glossary), client)
        passed = check_translations(checker, profile, screens, images)
    except (CannotCheck, MissingApiKey) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED
    return OK if passed else PROBLEM


if __name__ == "__main__":
    sys.exit(main())
