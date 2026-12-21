"""측정 설정 (`config/benchmark.yaml`) 읽기 · 검증.

설계 근거: BR-U0-05 ~ 08 · 18, NFR-U0-04 · 09 · 14, PT-P3, NFR Design Q14 B · Q15 B.
상대 경로는 프로젝트 루트 (설정 파일 폴더의 상위) 기준이다.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from screen_translator.handlers.image_ops import Region, RegionError, RegionPart, RegionSpec, StackedRegion, validate_scale
from screen_translator.translation.model_client import MAX_TOKENS_PARAMS

# ollama = Ollama 전용 조회 (버전 · 올라간 모델 · VRAM 비우기) 사용, openai = OpenAI 호환 /v1 만 있는 외부 서버 (조회 생략)
SERVER_TYPES = ("ollama", "openai")


class ConfigError(ValueError):
    """측정 설정 오류. 측정을 시작하지 않는다 (BR-U0-06)."""


@dataclass(frozen=True)
class ModelSpec:
    name: str
    notes: str = ""


@dataclass(frozen=True)
class BenchmarkConfig:
    base_url: str
    api_key_env: str | None
    server_type: str
    expected_context_length: int
    models: tuple[ModelSpec, ...]
    regions: tuple[Region, ...]
    scales: tuple[float, ...]
    runs_per_image: int
    timeout_s: float
    warmup_timeout_s: float
    connect_timeout_s: float
    max_tokens: int
    max_tokens_param: str
    temperature: float | None
    reasoning_effort: str | None
    png_compress_level: int
    manifest_path: Path
    output_dir: Path
    vram_total_mb: int
    vram_margin_mb: int
    vram_duration_s: float
    vram_interval_s: float

    @property
    def ollama_url(self) -> str:
        """Ollama 전용 API 주소 (`/v1` 을 뗀 주소)."""
        url = self.base_url.rstrip("/")
        return url[: -len("/v1")] if url.endswith("/v1") else url


def _section(data: dict, name: str) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ConfigError(f"설정 {name} 은 항목 묶음이어야 함")
    return value


def _positive(value: Any, name: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"설정 {name} 은 0 보다 큰 수여야 함: {value!r}")
    return float(value)


def _rect(name: str, r: dict) -> RegionSpec:
    return RegionSpec(name, float(r["x"]), float(r["y"]), float(r["width"]), float(r["height"]))


def _parse_region(name: str, r: Any) -> Region:
    """x · y · width · height = 한 영역, parts = 이어 붙인 영역 (조각마다 rotate 선택, 시계 방향 각도)."""
    if not isinstance(r, dict):
        raise TypeError("영역은 항목 묶음이어야 함")
    if "parts" not in r:
        return _rect(name, r)
    parts = r["parts"]
    if not isinstance(parts, list):
        raise TypeError("parts 는 목록이어야 함")
    return StackedRegion(
        name,
        tuple(
            RegionPart(_rect(f"{name}[{i}]", p), int(p.get("rotate", 0)))
            for i, p in enumerate(parts)
        ),
    )


def parse_config(data: dict, root: Path) -> BenchmarkConfig:
    if not isinstance(data, dict):
        raise ConfigError("설정 파일이 비었거나 형식이 맞지 않음")
    server = _section(data, "server")
    measurement = _section(data, "measurement")
    generation = _section(data, "generation")
    image = _section(data, "image")
    paths = _section(data, "paths")
    vram = _section(data, "vram")

    base_url = server.get("base_url")
    if not isinstance(base_url, str) or not base_url.startswith(("http://", "https://")):
        raise ConfigError(f"server.base_url 이 주소가 아님: {base_url!r}")

    raw_models = data.get("models") or []
    models = tuple(
        ModelSpec(name=m["name"], notes=str(m.get("notes", "")))
        for m in raw_models
        if isinstance(m, dict) and isinstance(m.get("name"), str) and m["name"]
    )
    if not models or len(models) != len(raw_models):
        raise ConfigError("models 에 name 이 있는 모델을 1개 이상 적어야 함")

    raw_regions = data.get("regions") or {}
    if not isinstance(raw_regions, dict) or not raw_regions:
        raise ConfigError("regions 에 영역을 1개 이상 적어야 함")
    regions = []
    for name, r in raw_regions.items():
        try:
            region = _parse_region(str(name), r)
            region.validate()
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigError(f"영역 {name}: {exc}") from exc
        regions.append(region)

    raw_scales = data.get("scales") or []
    try:
        scales = tuple(float(s) for s in raw_scales)
        for s in scales:
            validate_scale(s)
    except (TypeError, ValueError, RegionError) as exc:
        raise ConfigError(f"scales: {exc}") from exc
    if not scales:
        raise ConfigError("scales 에 축소 비율을 1개 이상 적어야 함")

    runs = measurement.get("runs_per_image", 3)
    if not isinstance(runs, int) or runs < 1:
        raise ConfigError(f"measurement.runs_per_image 는 1 이상 정수: {runs!r}")

    png_level = image.get("png_compress_level", 1)
    if not isinstance(png_level, int) or not 0 <= png_level <= 9:
        raise ConfigError(f"image.png_compress_level 은 0 ~ 9: {png_level!r}")

    max_tokens = generation.get("max_tokens", 512)
    if not isinstance(max_tokens, int) or max_tokens < 1:
        raise ConfigError(f"generation.max_tokens 는 1 이상 정수: {max_tokens!r}")

    max_tokens_param = generation.get("max_tokens_param", "max_tokens")
    if max_tokens_param not in MAX_TOKENS_PARAMS:
        raise ConfigError(f"generation.max_tokens_param 은 {', '.join(MAX_TOKENS_PARAMS)} 중 하나: {max_tokens_param!r}")

    temperature = generation.get("temperature", 0.1)
    if temperature is not None:
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not 0 <= temperature <= 2:
            raise ConfigError(f"generation.temperature 는 0 ~ 2 또는 null (보내지 않음): {temperature!r}")
        temperature = float(temperature)

    server_type = server.get("type", "ollama")
    if server_type not in SERVER_TYPES:
        raise ConfigError(f"server.type 은 {', '.join(SERVER_TYPES)} 중 하나: {server_type!r}")

    reasoning = generation.get("reasoning_effort", "none")
    if reasoning is not None and not isinstance(reasoning, str):
        raise ConfigError("generation.reasoning_effort 는 문자열 또는 null")

    def path_of(key: str, default: str) -> Path:
        p = Path(paths.get(key, default))
        return p if p.is_absolute() else root / p

    return BenchmarkConfig(
        base_url=base_url,
        api_key_env=server.get("api_key_env") or None,
        server_type=server_type,
        expected_context_length=int(server.get("expected_context_length", 8192)),
        models=models,
        regions=tuple(regions),
        scales=scales,
        runs_per_image=runs,
        timeout_s=_positive(measurement.get("timeout_s", 60), "measurement.timeout_s"),
        warmup_timeout_s=_positive(measurement.get("warmup_timeout_s", 300), "measurement.warmup_timeout_s"),
        connect_timeout_s=_positive(measurement.get("connect_timeout_s", 3), "measurement.connect_timeout_s"),
        max_tokens=max_tokens,
        max_tokens_param=max_tokens_param,
        temperature=temperature,
        reasoning_effort=reasoning,
        png_compress_level=png_level,
        manifest_path=path_of("manifest", "test/data/manifest.yaml"),
        output_dir=path_of("output_dir", "data/benchmarks"),
        vram_total_mb=int(_positive(vram.get("total_mb", 24576), "vram.total_mb")),
        vram_margin_mb=int(_positive(vram.get("margin_mb", 1536), "vram.margin_mb")),
        vram_duration_s=_positive(vram.get("duration_s", 600), "vram.duration_s"),
        vram_interval_s=_positive(vram.get("interval_s", 1), "vram.interval_s"),
    )


def load_config(path: Path) -> BenchmarkConfig:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"설정 파일이 없음: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return parse_config(data, root=path.resolve().parent.parent)
