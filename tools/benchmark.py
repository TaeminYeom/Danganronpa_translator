"""응답 시간 측정 도구 (U0 latency-spike). 기존 translate.py 를 대체한다.

사용법 (프로젝트 루트에서, .venv 활성화 후)::

    python tools/benchmark.py run                       # 모든 조합 측정 (게임 끈 상태)
    python tools/benchmark.py run --region dialogue_box --scale 0.5
    python tools/benchmark.py vram                      # 게임하는 동안 VRAM 기록 (기본 10분)
    python tools/benchmark.py vram --duration 300

설정: config/benchmark.yaml, 이미지 목록: test/data/manifest.yaml, 결과: data/benchmarks/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screen_translator.config.secrets import MissingApiKey, SecretResolver  # noqa: E402
from screen_translator.translation.model_client import EndpointConfig, OpenAICompatibleClient  # noqa: E402
from tools.bench.config import BenchmarkConfig, ConfigError, ModelSpec, load_config  # noqa: E402
from tools.bench.manifest import ManifestError, load_manifest, select_benchmark_images  # noqa: E402
from tools.bench.ollama_info import ExternalServerInfo, OllamaInfo  # noqa: E402
from tools.bench.runner import BenchmarkRunner, console_confirm  # noqa: E402
from tools.bench.vram import GpuQueryError, VramRecorder  # noqa: E402

DEFAULT_CONFIG = ROOT / "config" / "benchmark.yaml"


def _client_factory(cfg: BenchmarkConfig):
    resolver = SecretResolver(ROOT / "config" / "secrets.yaml")
    api_key = resolver.resolve(base_url=cfg.base_url, api_key_env=cfg.api_key_env)
    clients: dict[str, OpenAICompatibleClient] = {}

    def factory(model: ModelSpec) -> OpenAICompatibleClient:
        if model.name not in clients:
            clients[model.name] = OpenAICompatibleClient(
                EndpointConfig(
                    base_url=cfg.base_url,
                    model=model.name,
                    api_key=api_key,
                    connect_timeout_s=cfg.connect_timeout_s,
                    timeout_s=cfg.timeout_s,
                )
            )
        return clients[model.name]

    return factory


def cmd_run(args: argparse.Namespace) -> int:
    try:
        cfg = load_config(args.config)
        images = select_benchmark_images(load_manifest(cfg.manifest_path))
        factory = _client_factory(cfg)
    except (ConfigError, ManifestError, MissingApiKey) as exc:
        print(f"측정을 시작하지 않습니다: {exc}")
        return 2
    info = OllamaInfo(cfg.ollama_url) if cfg.server_type == "ollama" else ExternalServerInfo()
    runner = BenchmarkRunner(cfg, images, factory, info)
    combos = runner.combinations(models=args.model or (), regions=args.region or (), scales=args.scale or ())
    result = runner.run(combos)
    return 0 if result.started else 1


def cmd_vram(args: argparse.Namespace) -> int:
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(f"기록을 시작하지 않습니다: {exc}")
        return 2
    recorder = VramRecorder(
        OllamaInfo(cfg.ollama_url),
        confirm=console_confirm,
        total_mb=cfg.vram_total_mb,
        margin_mb=cfg.vram_margin_mb,
    )
    try:
        report = recorder.record(
            duration_s=args.duration or cfg.vram_duration_s,
            interval_s=args.interval or cfg.vram_interval_s,
            output_dir=cfg.output_dir,
        )
    except GpuQueryError as exc:
        print(f"GPU 메모리를 읽을 수 없어 기록을 끝냅니다: {exc}")
        return 1
    return 0 if report and report.path else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="VLM 응답 시간 측정 · VRAM 기록 (U0)")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="조합별 응답 시간 측정 (게임을 끈 상태)")
    run.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    run.add_argument("--model", action="append", help="이 모델만 (여러 번 지정 가능)")
    run.add_argument("--region", action="append", help="이 영역만 (full, dialogue_box, dialogue_stacked)")
    run.add_argument("--scale", action="append", type=float, help="이 축소 비율만 (1.0, 0.5)")
    run.set_defaults(func=cmd_run)

    vram = sub.add_parser("vram", help="게임하는 동안 GPU 메모리 기록 · 모델 VRAM 상한 계산")
    vram.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    vram.add_argument("--duration", type=float, help="기록 시간 (초, 기본 설정값 600)")
    vram.add_argument("--interval", type=float, help="기록 간격 (초, 기본 설정값 1)")
    vram.set_defaults(func=cmd_vram)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
