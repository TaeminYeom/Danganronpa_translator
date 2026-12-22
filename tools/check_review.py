"""번역 품질 확인 도구: 재번역 루프의 평가와 수동 재번역이 기준을 지키는지 본다 (NFR-U3-20 ~ 23, 51).

게임은 필요 없고 모델 서버가 필요하다. 앱과 같은 코드로 번역하며, 기록은 저장하지 않는다. 사용법 (프로젝트 루트에서)::

    .venv\\Scripts\\python.exe tools/check_review.py --profile sdr2

종료 코드: 0 합격, 1 기준 미달, 2 확인하지 못함
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from PIL import Image  # noqa: E402

from screen_translator.capture.source import Frame  # noqa: E402
from screen_translator.config.models import ReviewSettings  # noqa: E402
from screen_translator.config.runtime import RuntimeConfig  # noqa: E402
from screen_translator.config.secrets import MissingApiKey  # noqa: E402
from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound  # noqa: E402
from screen_translator.glossary.loader import open_glossary  # noqa: E402
from screen_translator.handlers.parsing import TranslationResult  # noqa: E402
from screen_translator.handlers.prompt import text_was_dropped  # noqa: E402
from screen_translator.pipeline.jobs import OutcomeKind, TranslationJob, Trigger  # noqa: E402
from screen_translator.pipeline.last_dialogue import LastDialogue  # noqa: E402
from screen_translator.pipeline.translate_job import JobResult, JobTranslator, RequestSetup  # noqa: E402
from screen_translator.review.reviewer import ReviewVerdict, review  # noqa: E402
from screen_translator.storage.store import TranslationStore  # noqa: E402
from screen_translator.translation.context import ContextMemory  # noqa: E402
from screen_translator.translation.model_client import (  # noqa: E402
    EndpointConfig,
    ModelClient,
    ModelError,
    ModelGenerationError,
    OpenAICompatibleClient,
)
from tools.check_glossary import CannotCheck, Sample, load_samples, open_client, read_screen  # noqa: E402

FOLDER = "test/data_4k"
BAD_FILE = "bad_translations.yaml"
MAX_FALSE_ALARMS = 1  # 정상 번역 19개 가운데 (NFR-U3-20)
MIN_FOUND = 8  # 틀린 번역 10개 가운데 (NFR-U3-20)
MIN_FIXED = 9  # 틀린 번역 10개 가운데 (NFR-U3-22)

OK, PROBLEM, NOT_CHECKED = 0, 1, 2


@dataclass(frozen=True)
class BadTranslation:
    """일부러 틀리게 만든 번역."""

    sample: Sample
    translation: str
    mistake: str
    fixed: str  # 고친 번역에서 찾는 글 (정규식)

    def is_fixed(self, translation: str) -> bool:
        return re.search(self.fixed, translation, re.DOTALL) is not None


def load_bad(path: Path, samples: Sequence[Sample]) -> list[BadTranslation]:
    by_name = {s.path.name: s for s in samples}
    items = yaml.safe_load(path.read_text(encoding="utf-8"))["items"]
    return [BadTranslation(by_name[i["file"]], i["translation"], i["mistake"], i["fixed"]) for i in items]


def _line(text: str) -> str:
    return " / ".join(text.splitlines())


class ReviewChecker:
    def __init__(self, config: RuntimeConfig, client: ModelClient, *, clock=time.perf_counter) -> None:
        # 평가는 여기서 따로 부른다. 번역 안에서 평가 · 재번역하지 않게 끈다
        self._config = replace(config, settings=replace(config.settings, review=ReviewSettings(enabled=False)))
        self._client = client
        self._clock = clock
        self._setup = RequestSetup(self._config)
        # 직접 고른 작업만 보내므로 저장된 번역을 찾지도 쓰지도 않는다. 파일을 열지 않는다
        self._translator = JobTranslator(client, TranslationStore(Path("unused")), ContextMemory(0))
        self._times: dict[str, list[float]] = {"번역": [], "평가": [], "재번역": []}

    def _timed(self, name: str, action: Callable[[], Any]) -> Any:
        start = self._clock()
        done = action()
        self._times[name].append(self._clock() - start)
        return done

    def prepare(self) -> None:
        """모델을 올려 둔다. 걸린 시간은 세지 않는다."""
        limit_s = self._config.settings.server.prepare_timeout_s
        try:
            self._client.chat(self._setup.warm_up_messages(), self._config.options, timeout_s=limit_s)
        except ModelGenerationError:
            pass
        except ModelError as exc:
            raise CannotCheck(f"모델 서버에 요청하지 못함: {exc}") from exc

    def _run(self, name: str, job: TranslationJob) -> JobResult:
        done: JobResult = self._timed(name, lambda: self._translator.translate(job, self._setup))
        outcome = done.outcome
        if outcome.server_failed or (outcome.error_kind is not None and outcome.error_kind.is_server):
            raise CannotCheck(f"모델 서버에 요청하지 못함: {outcome.error_kind.value} {outcome.error_detail}")
        if outcome.text_dropped:
            raise CannotCheck("서버가 용어집을 읽지 않음: 서버의 문맥 한도 (OLLAMA_CONTEXT_LENGTH) 를 확인해 주세요")
        return done

    def _translate(self, frame: Frame) -> LastDialogue | None:
        # 대사 화면이 아닌 것으로 넣으면 캐시 · 문맥을 쓰지 않는다
        job = TranslationJob(frame.no, Trigger.MANUAL, frame, 0.0, None, on_dialogue=False)
        done = self._run("번역", job)
        return done.last if done.outcome.kind is OutcomeKind.OK else None

    def _improve(self, target: LastDialogue) -> str | None:
        """수동 재번역을 처음 눌렀을 때의 번역."""
        job = TranslationJob(target.frame.no, Trigger.IMPROVE, target.frame, 0.0, None, target=target)
        outcome = self._run("재번역", job).outcome
        return outcome.result.translation if outcome.kind is OutcomeKind.OK and outcome.result else None

    def _review(self, frame: Frame, result: TranslationResult) -> ReviewVerdict:
        handler = self._setup.registry.get("dialogue")
        prepared = handler.crop(Image.fromarray(frame.image))

        def ask(task: str) -> str:
            messages = handler.build_messages(prepared, self._config.glossary, task=task)
            response = self._client.chat(
                messages, self._config.options, timeout_s=self._config.settings.server.timeout_s
            )
            if text_was_dropped(messages[0].text, response.input_tokens):
                raise CannotCheck("서버가 용어집을 읽지 않음: 서버의 문맥 한도를 확인해 주세요")
            return response.text

        verdict: ReviewVerdict = self._timed("평가", lambda: review(result, self._config.glossary, ask))
        if verdict.server_failed:
            raise CannotCheck("모델 서버에 평가를 요청하지 못함")
        return verdict

    def run(
        self, samples: Sequence[Sample], bad: Sequence[BadTranslation], show: Callable[[str], None] = print
    ) -> bool:
        self.prepare()
        base_size = self._config.profile.capture_target.base_size
        frames = {s.path: Frame(n, read_screen(s.path, base_size), 0.0) for n, s in enumerate(samples, 1)}

        show(f"\n[정상 번역 {len(samples)}개] 평가가 틀렸다고 하면 안 됩니다")
        alarms, failed, changed = 0, 0, []
        for sample in samples:
            target = self._translate(frames[sample.path])
            if target is None:
                failed += 1
                show(f"  ⚠️ {sample.path.name}: 번역 실패")
                continue
            verdict = self._review(target.frame, target.result)
            alarms += not verdict.passed
            text = _line(target.result.translation)
            show(f"  {'통과' if verdict.passed else '⚠️ 틀렸다고 함: ' + '; '.join(verdict.reasons)} | {text}")
            improved = self._improve(target)
            if improved != target.result.translation:
                changed.append((_line(target.result.source), text, _line(improved) if improved else "(번역 실패)"))
        normal_times = [t + r for t, r in zip(self._times["번역"], self._times["평가"])] if not failed else []

        show(f"\n[틀린 번역 {len(bad)}개] 평가가 찾고, 수동 재번역이 고쳐야 합니다")
        found = fixed = 0
        fix_times = []
        for item in bad:
            frame = frames[item.sample.path]
            result = TranslationResult(item.sample.speaker, "", item.sample.source or "", item.translation)
            verdict = self._review(frame, result)
            improved = self._improve(LastDialogue(0, frame, result, translations=(item.translation,)))
            good = improved is not None and item.is_fixed(improved)
            found, fixed = found + (not verdict.passed), fixed + good
            fix_times.append(self._times["평가"][-1] + self._times["재번역"][-1])
            show(f"  {_line(item.translation)}  ({item.mistake})")
            show(f"    {'찾음 (' + verdict.checked_by + ')' if not verdict.passed else '❌ 찾지 못함'}: {'; '.join(verdict.reasons)}")
            show(f"    {'고침' if good else '❌ 고치지 못함'}: {_line(improved or '(번역 실패)')}")

        if changed:
            show("\n[읽고 판단할 것] 수동 재번역이 정상 번역을 바꾼 것. 원문에 없는 내용을 더했으면 미달입니다 (NFR-U3-23)")
            for source, before, after in changed:
                show(f"  {source}\n    전: {before}\n    후: {after}")

        show("")
        for name, times in self._times.items():
            if times:
                show(f"{name} 시간: 중앙값 {statistics.median(times):.2f}초, 최대 {max(times):.2f}초")
        if normal_times and fix_times:
            translate = statistics.median(self._times["번역"])
            show(
                f"재번역 루프를 켰을 때: 평가를 통과하면 중앙값 {statistics.median(normal_times):.2f}초, "
                f"한 번 다시 번역하면 중앙값 {translate + statistics.median(fix_times):.2f}초"
            )
        checks = [
            (f"정상 번역을 틀렸다고 함 {alarms}/{len(samples)} (기준 {MAX_FALSE_ALARMS} 이하)", alarms <= MAX_FALSE_ALARMS),
            (f"틀린 번역을 찾음 {found}/{len(bad)} (기준 {MIN_FOUND} 이상)", found >= MIN_FOUND),
            (f"틀린 번역을 고침 {fixed}/{len(bad)} (기준 {MIN_FIXED} 이상)", fixed >= MIN_FIXED),
            *([(f"번역 실패 {failed}개", False)] if failed else []),
        ]
        for text, good in checks:
            show(f"{'✅' if good else '❌'} {text}")
        return all(good for _, good in checks)


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path = ROOT,
    make_client: Callable[[EndpointConfig], Any] = OpenAICompatibleClient,
) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="번역 평가와 수동 재번역의 품질을 확인합니다 (모델 서버 필요)")
    parser.add_argument("--profile", required=True, help="프로필 이름 (예: sdr2)")
    args = parser.parse_args(argv)

    try:
        settings, profile = ConfigStore(root / "config" / "settings.yaml", root / "profiles").load(args.profile)
        glossary, notice = open_glossary(root / "profiles" / args.profile, profile.glossary_path)
    except (ConfigError, ProfileNotFound) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED
    if notice:
        print(notice)
    samples, missing = load_samples(root, (FOLDER,))
    if missing or not samples:
        print(f"{FOLDER} 의 대사 화면 이미지가 없어 확인하지 못함 (없는 이미지 {missing}장)", file=sys.stderr)
        return NOT_CHECKED
    bad = load_bad(root / FOLDER / BAD_FILE, samples)
    try:
        client = open_client(root, settings, make_client)
        print(f"화면 {len(samples)}장으로 확인합니다 (모델 {settings.server.model})", flush=True)
        passed = ReviewChecker(RuntimeConfig(args.profile, settings, profile, glossary), client).run(samples, bad)
    except (CannotCheck, MissingApiKey) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED
    return OK if passed else PROBLEM


if __name__ == "__main__":
    sys.exit(main())
