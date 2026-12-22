"""용어집 확인 도구: 고친 용어집의 오류를 찾고, 저장된 대사 화면으로 번역을 미리 본다 (NFR-U2-52).

게임은 필요 없다. 용어집 파일은 읽기만 한다. 사용법 (프로젝트 루트에서)::

    .venv\\Scripts\\python.exe tools/check_glossary.py --profile sdr2               # 형식 · 표기 충돌 · 길이
    .venv\\Scripts\\python.exe tools/check_glossary.py --profile sdr2 --translate   # 번역까지 (모델 서버 필요)

종료 코드: 0 문제없음, 1 용어집 오류 또는 기준 미달, 2 확인하지 못함
"""

from __future__ import annotations

import argparse
import statistics
import sys
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from PIL import Image  # noqa: E402

from screen_translator.capture.window_capturer import fit_to_base  # noqa: E402
from screen_translator.config.models import Profile, Settings  # noqa: E402
from screen_translator.config.secrets import MissingApiKey, SecretResolver, is_local_url  # noqa: E402
from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound  # noqa: E402
from screen_translator.glossary.glossary import Glossary  # noqa: E402
from screen_translator.glossary.loader import open_glossary  # noqa: E402
from screen_translator.glossary.text import compact  # noqa: E402
from screen_translator.handlers.dialogue import DialogueHandler  # noqa: E402
from screen_translator.handlers.parsing import ParseError, TranslationResult  # noqa: E402
from screen_translator.handlers.prompt import TOKEN_LIMIT, estimate_tokens, text_was_dropped  # noqa: E402
from screen_translator.pipeline.result_processor import ResultProcessor  # noqa: E402
from screen_translator.translation.context import ContextMemory  # noqa: E402
from screen_translator.translation.model_client import (  # noqa: E402
    EndpointConfig,
    GenerationOptions,
    ModelClient,
    ModelError,
    ModelGenerationError,
    OpenAICompatibleClient,
)

SAMPLE_FOLDERS = ("test/data", "test/data_4k")
UNCONFIRMED = "미확인"  # 용어집의 note 에 적는 표시 (BR-U2-63)
RETRIES, FAIL_COUNT = 3, 2  # 틀린 화면은 3번 다시 번역해 2번 이상 틀리면 미달 (NFR-U2-20)

OK, PROBLEM, NOT_CHECKED = 0, 1, 2


class CannotCheck(Exception):
    """서버 · 이미지 문제로 확인할 수 없음."""


@dataclass(frozen=True)
class Sample:
    """저장된 대사 화면 1장과 정답. source 가 None 이면 정답 원문이 없다."""

    path: Path
    speaker: str
    source: str | None = None


@dataclass(frozen=True)
class Attempt:
    """번역 1번의 결과. result 가 None 이면 번역 실패."""

    result: TranslationResult | None
    elapsed_s: float
    problems: tuple[str, ...]
    terms: int = 0


def load_samples(root: Path, folders: Sequence[str] = SAMPLE_FOLDERS) -> tuple[list[Sample], int]:
    """목록에 있는 대사 화면과, 이미지 파일이 없어 뺀 수."""
    samples, missing = [], 0
    for folder in (root / name for name in folders):
        manifest = folder / "manifest.yaml"
        if not manifest.is_file():
            continue
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        for item in data.get("images") or []:
            if item.get("screen_type") != "dialogue":
                continue
            if (folder / item["file"]).is_file():
                samples.append(Sample(folder / item["file"], item.get("speaker") or "", item.get("source")))
            else:
                missing += 1
    return samples, missing


def read_screen(path: Path, base_size: tuple[int, int]) -> np.ndarray:
    """저장된 화면을 앱이 캡처한 것과 같은 크기 · 형식으로 읽는다."""
    with Image.open(path) as opened:
        rgba = np.asarray(opened.convert("RGBA"))
    return fit_to_base(np.ascontiguousarray(rgba[:, :, [2, 1, 0, 3]]), None, base_size)


def open_client(root: Path, settings: Settings, make_client: Callable[[EndpointConfig], Any]) -> Any:
    """설정의 모델 서버에 연결할 client. 외부 서버면 안내하고, 키가 없으면 MissingApiKey."""
    server = settings.server
    if not is_local_url(server.base_url):
        print(f"외부 서버 ({server.base_url}) 를 사용합니다. 화면 이미지와 용어집이 외부로 전송됩니다")
    secrets = SecretResolver(root / "config" / "secrets.yaml")
    api_key = secrets.resolve(base_url=server.base_url, api_key_env=server.api_key_env)
    return make_client(
        EndpointConfig(
            base_url=server.base_url,
            model=server.model,
            api_key=api_key,
            connect_timeout_s=server.connect_timeout_s,
            timeout_s=server.timeout_s,
        )
    )


def judge(glossary: Glossary, sample: Sample, result: TranslationResult) -> tuple[tuple[str, ...], int]:
    """틀린 점과 확인한 용어 수. 정답 원문이 있으면 그 원문에서 용어를 찾는다 (PU2-T4)."""
    problems = []
    known = glossary.speaker_name(sample.speaker)
    same_person = known is not None and glossary.speaker_name(result.speaker_source) == known
    if compact(result.speaker_source) != compact(sample.speaker) and not same_person:
        problems.append(f"화자: 정답 '{sample.speaker}', 읽은 것 '{result.speaker_source}'")
    source = result.source if sample.source is None else sample.source
    for miss in glossary.check(replace(result, source=source)):
        problems.append(f"용어: '{miss.source}' 이(가) '{miss.expected}' 로 번역되지 않음")
    return tuple(problems), len(glossary.terms_in(source))


class Checker:
    """앱과 같은 코드로 화면을 번역하고 판정한다. 직전 대사는 넣지 않는다."""

    def __init__(self, glossary: Glossary, profile: Profile, settings: Settings, client: ModelClient) -> None:
        self._glossary = glossary
        self._base_size = profile.capture_target.base_size
        self._handler = DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction)
        self._client = client
        self._server = settings.server
        generation = settings.generation
        self._options = GenerationOptions(
            max_tokens=generation.max_tokens,
            temperature=generation.temperature,
            reasoning_effort=generation.reasoning_effort,
        )

    def _chat(self, image: Image.Image, timeout_s: float):
        messages = self._handler.build_messages(self._handler.crop(image), self._glossary)
        try:
            response = self._client.chat(messages, self._options, timeout_s=timeout_s)
        except ModelGenerationError:
            raise
        except ModelError as exc:
            raise CannotCheck(f"모델 서버에 요청하지 못함: {exc}") from exc
        if text_was_dropped(messages[0].text, response.input_tokens):
            raise CannotCheck("서버가 용어집을 읽지 않음: 서버의 문맥 한도 (OLLAMA_CONTEXT_LENGTH) 를 확인해 주세요")
        return response

    def prepare(self) -> None:
        """빈 화면으로 모델을 올려 둔다. 걸린 시간은 세지 않는다."""
        try:
            self._chat(Image.new("RGB", self._base_size), self._server.prepare_timeout_s)
        except ModelGenerationError:
            pass  # 생성이 도중에 멈춰도 모델은 올라와 있음

    def attempt(self, sample: Sample) -> Attempt:
        image = Image.fromarray(read_screen(sample.path, self._base_size))
        spent, reason = 0.0, ""
        for _ in range(2):  # 앱처럼 형식 오류와 생성 중단은 한 번만 다시 요청 (BR-U1-42)
            try:
                response = self._chat(image, self._server.timeout_s)
                spent += response.elapsed_s
                result = self._handler.parse(response, allow_empty=True)
            except (ParseError, ModelGenerationError) as exc:
                reason = str(exc)
                continue
            shown = ResultProcessor(ContextMemory(0)).process(result, self._glossary, seen_at=datetime.now()).result
            problems, terms = judge(self._glossary, sample, shown)
            return Attempt(shown, spent, problems, terms)
        return Attempt(None, spent, (f"번역 실패: {reason}",))

    def run(self, samples: Sequence[Sample], show: Callable[[str], None] = print) -> bool:
        """모든 화면을 번역해 보여 주고 합격 여부를 돌려준다."""
        self.prepare()
        times, failed, terms = [], [], 0
        for number, sample in enumerate(samples, 1):
            first = self.attempt(sample)
            terms += first.terms
            if first.result is None:
                show(f"[{number}/{len(samples)}] {sample.path.name}  (번역 실패)")
            else:
                times.append(first.elapsed_s)
                speaker = first.result.speaker_translation or "화자 없음"
                text = " / ".join(first.result.translation.splitlines()) or "(대사 없음)"
                show(f"[{number}/{len(samples)}] {first.elapsed_s:.2f}초 {speaker}: {text}")
            if first.problems:
                again = [self.attempt(sample) for _ in range(RETRIES)]
                wrong = sum(bool(a.problems) for a in again)
                show(f"    ⚠️ {'; '.join(first.problems)} → 다시 {RETRIES}번 번역해 {wrong}번 틀림")
                if wrong >= FAIL_COUNT:
                    failed.append((sample, first.problems))
        show("")
        if times:
            show(f"시간: 중앙값 {statistics.median(times):.2f}초, 최대 {max(times):.2f}초")
        show(f"확인한 것: 화면 {len(samples)}장의 화자, 용어 {terms}번")
        for sample, problems in failed:
            show(f"  ❌ {sample.path.name}: {'; '.join(problems)}")
        show("✅ 합격: 화자와 용어가 모두 용어집대로 나옴" if not failed else f"❌ 미달: 화면 {len(failed)}장")
        return not failed


def describe(glossary: Glossary, prefix: str, show: Callable[[str], None] = print) -> None:
    speech = sum(bool(e.speech) for e in glossary.entries())
    show(f"항목 {len(glossary)}개, 원어 {len(glossary.forms())}개, 말투 {speech}명")
    show(f"길이: 토큰 어림값 {estimate_tokens(prefix):,} / 한도 {TOKEN_LIMIT:,}")
    unconfirmed = [e for e in glossary.entries() if UNCONFIRMED in e.note]
    if unconfirmed:
        show(f"\n표기나 말투를 자료에서 확인하지 못한 항목 {len(unconfirmed)}개:")
        for entry in unconfirmed:
            show(f"  {entry.source} = {entry.target}  ({entry.note})")


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path = ROOT,
    make_client: Callable[[EndpointConfig], Any] = OpenAICompatibleClient,
) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="용어집을 검사하고 번역을 미리 봅니다")
    parser.add_argument("--profile", required=True, help="프로필 이름 (예: sdr2)")
    parser.add_argument("--translate", action="store_true", help="저장된 대사 화면을 번역해 확인 (모델 서버 필요)")
    args = parser.parse_args(argv)

    try:
        settings, profile = ConfigStore(root / "config" / "settings.yaml", root / "profiles").load(args.profile)
    except (ConfigError, ProfileNotFound) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED
    try:
        glossary, notice = open_glossary(root / "profiles" / args.profile, profile.glossary_path)
    except ConfigError as exc:
        print(f"용어집에 잘못된 항목이 {len(exc.issues)}개 있습니다\n{exc}", file=sys.stderr)
        return PROBLEM
    if glossary is None:
        print(notice, file=sys.stderr)
        return NOT_CHECKED

    prompt = DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction).prompt
    describe(glossary, prompt.prefix(glossary))
    if too_long := prompt.too_long(glossary):
        print(too_long, file=sys.stderr)
        return PROBLEM
    print("\n✅ 용어집의 형식 · 표기 충돌 · 길이에 문제가 없습니다")
    if not args.translate:
        return OK

    samples, missing = load_samples(root)
    if not samples:
        print(f"저장된 대사 화면이 없어 번역을 확인하지 못함 ({', '.join(SAMPLE_FOLDERS)})", file=sys.stderr)
        return NOT_CHECKED
    if missing:
        print(f"이미지 파일이 없는 화면 {missing}장은 건너뜁니다")
    try:
        client = open_client(root, settings, make_client)
        print(f"\n저장된 대사 화면 {len(samples)}장을 번역합니다 (모델 {settings.server.model})", flush=True)
        passed = Checker(glossary, profile, settings, client).run(samples)
    except (CannotCheck, MissingApiKey) as exc:
        print(exc, file=sys.stderr)
        return NOT_CHECKED
    return OK if passed else PROBLEM


if __name__ == "__main__":
    sys.exit(main())
