"""측정 실행 (BenchmarkRunner).

설계 근거: BR-U0-14 ~ 22, NFR-U0-05 · 06 · 10 · 15 · 16 · 17 · 24, PT-R3 · R4 · R5 · P1 · P7 · S2 · SE1.
흐름: 로컬 주소 확인 → 서버 확인 → 이미지 읽기 → 전처리 (시간 기록) → 조합마다 예열 → 1 · 2 · 3회차 → 집계 · 결과 파일.
"""

from __future__ import annotations

import itertools
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol, Sequence

from PIL import Image

from screen_translator.config.secrets import is_local_url
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.image_ops import PreparedImage, prepare
from screen_translator.handlers.parsing import ParseError
from screen_translator.translation.model_client import (
    GenerationOptions,
    ModelClient,
    ModelGenerationError,
    ModelHTTPError,
    ModelTimeout,
    ModelUnavailable,
)
from tools.bench.config import BenchmarkConfig, ModelSpec
from tools.bench.manifest import BenchmarkImage
from tools.bench.ollama_info import LoadedModel, ServerUnreachable
from tools.bench.records import (
    OK,
    PARSE_ERROR,
    SERVER_ERROR,
    TIMEOUT,
    WARMUP_ATTEMPT,
    Combination,
    Run,
)
from tools.bench.report import (
    CsvRunWriter,
    ModelServerInfo,
    SessionInfo,
    console_table,
    latest_vram_budget_mb,
    write_summary_md,
)
from tools.bench.stats import CombinationSummary, summarize

CONSECUTIVE_FAILURE_LIMIT = 3


class ServerInfo(Protocol):
    def version(self) -> str: ...
    def is_alive(self) -> bool: ...
    def loaded_models(self) -> list[LoadedModel]: ...
    def model_digest(self, name: str) -> str | None: ...
    def unload(self, name: str) -> bool: ...


def console_confirm(prompt: str) -> bool:
    """콘솔에서 y 를 받아야 진행. 콘솔이 아니면 진행하지 않음 (PT-SE1)."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    return input(f"{prompt} [y/N] ").strip().lower() == "y"


@dataclass
class SessionResult:
    started: bool
    summaries: list[CombinationSummary] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)
    csv_path: Path | None = None
    md_path: Path | None = None
    stopped_reason: str = ""
    interrupted: bool = False


class BenchmarkRunner:
    def __init__(
        self,
        config: BenchmarkConfig,
        images: Sequence[BenchmarkImage],
        client_factory: Callable[[ModelSpec], ModelClient],
        info: ServerInfo,
        *,
        out: Callable[[str], None] = print,
        confirm: Callable[[str], bool] = console_confirm,
        clock: Callable[[], float] = time.perf_counter,
        now: Callable[[], datetime] = datetime.now,
        load_image: Callable[[Path], Image.Image] | None = None,
        tag_factory: Callable[[], str] = lambda: uuid.uuid4().hex[:12],
    ) -> None:
        self.config = config
        self.images = list(images)
        self.client_factory = client_factory
        self.info = info
        self.out = out
        self.confirm = confirm
        self.clock = clock
        self.now = now
        self.load_image = load_image or _load_rgb
        self.tag_factory = tag_factory
        self.options = GenerationOptions(
            max_tokens=config.max_tokens,
            temperature=config.temperature,
            reasoning_effort=config.reasoning_effort,
            max_tokens_param=config.max_tokens_param,
        )

    # -- 준비 -------------------------------------------------------------

    def combinations(
        self, models: Sequence[str] = (), regions: Sequence[str] = (), scales: Sequence[float] = ()
    ) -> list[Combination]:
        """조합 = 모델 × 영역 × 축소. 인자로 일부만 고를 수 있음."""
        product = itertools.product(self.config.models, self.config.regions, self.config.scales)
        chosen = [
            (m, r, s)
            for m, r, s in product
            if (not models or m.name in models) and (not regions or r.name in regions) and (not scales or s in scales)
        ]
        return [Combination(i, m, r, s) for i, (m, r, s) in enumerate(chosen, start=1)]

    def _preprocess(
        self, loaded: dict[str, Image.Image], combos: Sequence[Combination]
    ) -> dict[tuple[str, float, str], tuple[PreparedImage, float]]:
        """영역 · 축소 · 이미지마다 전처리를 미리 하고 시간을 잰다 (PT-P1)."""
        first = next(iter(loaded.values()))
        prepare(first, combos[0].region, combos[0].scale, self.config.png_compress_level)  # 첫 호출 지연 제외
        prepared: dict[tuple[str, float, str], tuple[PreparedImage, float]] = {}
        for region, ratio in dict.fromkeys((c.region, c.scale) for c in combos):
            for name, image in loaded.items():
                start = self.clock()
                result = prepare(image, region, ratio, self.config.png_compress_level)
                prepared[(region.name, ratio, name)] = (result, self.clock() - start)
        return prepared

    # -- 측정 1회 ---------------------------------------------------------

    def _measure(
        self,
        client: ModelClient,
        handler: DialogueHandler,
        combo: Combination,
        image_name: str,
        attempt: int,
        prepared: PreparedImage,
        preprocess_s: float,
        timeout_s: float,
    ) -> Run:
        base = dict(
            combination=combo.label,
            model=combo.model.name,
            region=combo.region.name,
            scale=combo.scale,
            image=image_name,
            attempt=attempt,
            preprocess_s=preprocess_s,
            image_width=prepared.width,
            image_height=prepared.height,
            image_bytes=len(prepared.png),
        )
        # 요청마다 다른 표시를 붙여 서버 캐시 재사용을 막음 (NFR-U0-05: 실제 게임처럼 매번 처음 보는 화면)
        messages = handler.build_messages(prepared, request_tag=self.tag_factory())
        start = self.clock()
        try:
            response = client.chat(messages, self.options, timeout_s=timeout_s)
        except ModelTimeout as exc:
            elapsed = self.clock() - start
            return Run(outcome=TIMEOUT, elapsed_s=elapsed, total_s=preprocess_s + elapsed, error=str(exc), **base)
        except (ModelUnavailable, ModelHTTPError, ModelGenerationError) as exc:
            elapsed = self.clock() - start
            return Run(outcome=SERVER_ERROR, elapsed_s=elapsed, total_s=preprocess_s + elapsed, error=str(exc), **base)
        except Exception as exc:  # noqa: BLE001 - 측정 1회 단위 격리 (PT-R5)
            elapsed = self.clock() - start
            return Run(
                outcome=SERVER_ERROR, elapsed_s=elapsed, total_s=preprocess_s + elapsed,
                error=f"{type(exc).__name__}: {exc}", **base,
            )

        detail = dict(
            elapsed_s=response.elapsed_s,
            total_s=preprocess_s + response.elapsed_s,
            first_token_s=response.first_token_s,
            input_tokens=response.input_tokens,
            cached_tokens=response.cached_tokens,
            output_tokens=response.output_tokens,
            reasoning_chars=response.reasoning_chars,
            finish_reason=response.finish_reason,
            raw_text=response.text,
        )
        try:
            result = handler.parse(response)
        except ParseError as exc:
            return Run(outcome=PARSE_ERROR, error=str(exc), **base, **detail)
        return Run(
            outcome=OK,
            speaker_source=result.speaker_source,
            speaker_translation=result.speaker_translation,
            source=result.source,
            translation=result.translation,
            **base,
            **detail,
        )

    # -- 세션 -------------------------------------------------------------

    def run(self, combos: Sequence[Combination] | None = None) -> SessionResult:
        cfg = self.config
        combos = list(combos) if combos is not None else self.combinations()
        if not combos:
            self.out("측정할 조합이 없습니다 (선택 조건 확인)")
            return SessionResult(started=False, stopped_reason="조합 없음")

        if not is_local_url(cfg.base_url):
            self.out(f"경고: {cfg.base_url} 은 이 PC 가 아닙니다. 이미지 · 대사가 외부로 전송됩니다 (NFR-U0-17)")
            if not self.confirm("외부 주소로 측정을 진행할까요?"):
                self.out("측정하지 않았습니다")
                return SessionResult(started=False, stopped_reason="외부 주소 미확인")

        try:
            server_version = self.info.version()
        except ServerUnreachable as exc:
            self.out(f"모델 서버에 연결할 수 없어 측정을 시작하지 않습니다: {exc}")
            return SessionResult(started=False, stopped_reason="서버 없음")

        started_at = self.now()
        stamp = started_at.strftime("%Y%m%d-%H%M%S")
        csv_path = cfg.output_dir / f"{stamp}.csv"
        md_path = cfg.output_dir / f"{stamp}.md"
        session = SessionInfo(
            started_at=started_at.isoformat(timespec="seconds"),
            base_url=cfg.base_url,
            server_version=server_version,
            server_kind="Ollama" if cfg.server_type == "ollama" else "OpenAI 호환 외부 서버",
            settings={
                "runs_per_image": cfg.runs_per_image,
                "timeout_s": cfg.timeout_s,
                "warmup_timeout_s": cfg.warmup_timeout_s,
                "max_tokens": cfg.max_tokens,
                "max_tokens_param": cfg.max_tokens_param,
                "temperature": cfg.temperature,
                "reasoning_effort": cfg.reasoning_effort,
                "png_compress_level": cfg.png_compress_level,
            },
            image_count=len(self.images),
        )
        if len(self.images) == 1:
            session.warnings.append("측정 이미지가 1장이라 같은 요청이 연달아 가서 서버 캐시 영향을 받습니다 (NFR-U0-05)")

        per_combo = 1 + cfg.runs_per_image * len(self.images)
        self.out(
            f"조합 {len(combos)}개 × 요청 {per_combo}회 (예열 1 + {cfg.runs_per_image}회차 × 이미지 {len(self.images)}장)"
            f" = 총 {len(combos) * per_combo}회"
        )

        loaded = {image.name: self.load_image(image.path) for image in self.images}
        prepared = self._preprocess(loaded, combos)
        names = list(loaded)

        result = SessionResult(started=True, csv_path=csv_path, md_path=md_path)
        aborted: set[str] = set()
        seen_models: set[str] = set()
        try:
            loaded_at_start = {m.name for m in self.info.loaded_models()}
        except ServerUnreachable:
            loaded_at_start = set()
        current_model: str | None = None
        writer = CsvRunWriter(csv_path)
        try:
            for combo in combos:
                if result.stopped_reason:
                    break
                if combo.model.name != current_model:
                    current_model = combo.model.name
                    self._free_vram_for(current_model, seen_models - loaded_at_start, session)
                client = self.client_factory(combo.model)
                handler = DialogueHandler(combo.region, combo.scale, cfg.png_compress_level)
                consecutive = 0
                plan = [(WARMUP_ATTEMPT, names[0])] + [
                    (attempt, name) for attempt in range(1, cfg.runs_per_image + 1) for name in names
                ]
                for step, (attempt, name) in enumerate(plan, start=1):
                    image_prepared, pre_s = prepared[(combo.region.name, combo.scale, name)]
                    timeout = cfg.warmup_timeout_s if attempt == WARMUP_ATTEMPT else cfg.timeout_s
                    run = self._measure(client, handler, combo, name, attempt, image_prepared, pre_s, timeout)
                    writer.write(run)
                    result.runs.append(run)
                    kind = "예열" if attempt == WARMUP_ATTEMPT else f"{attempt}회차"
                    self.out(
                        f"[{combo.label} {step}/{len(plan)}] {combo.description} {kind} {name} → "
                        f"{run.outcome} {run.total_s:.2f}s"
                    )

                    if attempt == WARMUP_ATTEMPT and combo.model.name not in seen_models:
                        seen_models.add(combo.model.name)
                        session.models.append(self._model_info(combo.model.name, session))

                    consecutive = consecutive + 1 if run.outcome == SERVER_ERROR else 0
                    if consecutive >= CONSECUTIVE_FAILURE_LIMIT:
                        aborted.add(combo.label)
                        self.out(f"{combo.label}: 서버 실패 연속 {consecutive}회 → 조합 중단 (BR-U0-21)")
                        if not self.info.is_alive():
                            result.stopped_reason = "서버 응답 없음 (연속 실패 뒤 상태 확인 실패)"
                            self.out("서버가 응답하지 않아 측정을 멈춥니다. 그때까지의 결과를 저장합니다")
                        break
        except KeyboardInterrupt:
            result.interrupted = True
            self.out("사용자가 중단했습니다. 그때까지의 결과를 저장합니다")
        finally:
            writer.close()
            result.summaries = [
                summarize(c, [r for r in result.runs if r.combination == c.label], aborted=c.label in aborted)
                for c in combos
                if any(r.combination == c.label for r in result.runs)
            ]
            for s in result.summaries:
                if s.cache_hit_runs:
                    session.warnings.append(
                        f"{s.combination.label}: 입력 대부분이 캐시에 적중한 측정 {s.cache_hit_runs}건 (실제보다 빠를 수 있음, NFR-U0-05)"
                    )
                if s.reasoning_runs:
                    session.warnings.append(
                        f"{s.combination.label}: 사고 글이 나온 측정 {s.reasoning_runs}건 (think 끄기 확인 필요, NFR-U0-02)"
                    )
            session.stopped_reason = result.stopped_reason
            session.interrupted = result.interrupted
            write_summary_md(
                md_path, session, result.summaries, result.runs, csv_path, latest_vram_budget_mb(cfg.output_dir)
            )
            self.out("")
            self.out(console_table(result.summaries))
            self.out(f"\n결과: {csv_path}\n요약: {md_path}")
        return result

    def _free_vram_for(self, target: str, loaded_by_session: set[str], session: SessionInfo) -> None:
        """측정할 모델 말고 VRAM 에 올라가 있는 모델을 내린다.

        OLLAMA_KEEP_ALIVE=-1 이면 앞서 측정한 모델이 남아 VRAM 을 나눠 쓰게 되어 다음 모델의 측정이 느려진다
        (Step 14: TranslateGemma 12B 가 다른 모델과 함께 올라가 4.89초 → 단독 1.85초).
        이번 측정이 올린 모델은 바로 내리고, 사용자가 올려 둔 모델은 확인을 받은 뒤에만 내린다.
        """
        try:
            others = [m for m in self.info.loaded_models() if m.name != target]
        except ServerUnreachable as exc:
            session.warnings.append(f"{target}: 측정 전 적재 모델 확인 실패 ({exc})")
            return
        ours = [m for m in others if m.name in loaded_by_session]
        theirs = [m for m in others if m.name not in loaded_by_session]
        if theirs:
            listing = ", ".join(f"{m.name} ({m.size_vram / 2**20:,.0f} MB)" for m in theirs)
            self.out(f"경고: 측정할 모델 {target} 말고도 VRAM 에 올라가 있는 모델이 있습니다: {listing}")
            if self.confirm("측정 결과가 느려질 수 있습니다. 이 모델들을 내릴까요?"):
                ours += theirs
            else:
                session.warnings.append(
                    f"{target}: 다른 모델이 VRAM 에 올라가 있는 상태로 측정함 ({listing}). 실제보다 느릴 수 있음"
                )
        for m in ours:
            try:
                gone = self.info.unload(m.name)
            except ServerUnreachable as exc:
                gone = False
                self.out(f"{m.name} 내리기 실패: {exc}")
            if gone:
                self.out(f"{m.name} 을 VRAM 에서 내렸습니다 ({target} 측정 준비)")
            else:
                session.warnings.append(f"{target}: {m.name} 을 내리지 못한 상태로 측정함. 실제보다 느릴 수 있음")

    def _model_info(self, model: str, session: SessionInfo) -> ModelServerInfo:
        info = ModelServerInfo(model=model)
        try:
            info.digest = self.info.model_digest(model)
            for loaded in self.info.loaded_models():
                if loaded.name == model:
                    info.size_vram = loaded.size_vram
                    info.context_length = loaded.context_length
        except ServerUnreachable as exc:
            session.warnings.append(f"{model}: 서버 정보 조회 실패 ({exc})")
            return info
        if info.context_length is not None and info.context_length != self.config.expected_context_length:
            session.warnings.append(
                f"{model}: context_length {info.context_length} ≠ 기대값 {self.config.expected_context_length} "
                "(OLLAMA_CONTEXT_LENGTH 설정 · Ollama 재시작 확인, NFR-U0-09)"
            )
        return info


def _load_rgb(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGB")
