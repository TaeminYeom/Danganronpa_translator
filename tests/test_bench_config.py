"""측정 설정 · 이미지 목록 시험 (BR-U0-01 ~ 06)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from PIL import Image

from screen_translator.handlers.image_ops import StackedRegion
from tools.bench.config import ConfigError, load_config, parse_config
from tools.bench.manifest import ManifestError, load_manifest, select_benchmark_images

ROOT = Path(__file__).resolve().parent.parent


def base_data() -> dict:
    return {
        "server": {"base_url": "http://127.0.0.1:11501/v1", "expected_context_length": 8192},
        "models": [{"name": "m1"}],
        "regions": {"full": {"x": 0, "y": 0, "width": 1, "height": 1}},
        "scales": [1.0, 0.5],
        "measurement": {"runs_per_image": 3, "timeout_s": 60, "warmup_timeout_s": 300, "connect_timeout_s": 3},
        "generation": {"max_tokens": 512, "temperature": 0.1, "reasoning_effort": "none"},
        "image": {"png_compress_level": 1},
        "paths": {"manifest": "test/data/manifest.yaml", "output_dir": "data/benchmarks"},
    }


def test_valid_config_and_paths_relative_to_root(tmp_path):
    cfg = parse_config(base_data(), root=tmp_path)
    assert cfg.ollama_url == "http://127.0.0.1:11501"
    assert cfg.manifest_path == tmp_path / "test/data/manifest.yaml"
    assert cfg.scales == (1.0, 0.5)
    assert cfg.reasoning_effort == "none"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["server"].update(base_url="127.0.0.1:11501"),
        lambda d: d.update(models=[]),
        lambda d: d.update(models=[{"notes": "no name"}]),
        lambda d: d.update(regions={}),
        lambda d: d["regions"].update(bad={"x": 0.5, "y": 0, "width": 0.6, "height": 1}),
        lambda d: d["regions"].update(bad={"x": 0}),
        lambda d: d["regions"].update(bad={"parts": []}),
        lambda d: d["regions"].update(bad={"parts": [{"x": 0, "y": 0, "width": 1, "height": 1, "rotate": 45}]}),
        lambda d: d["regions"].update(bad={"parts": [{"x": 0}]}),
        lambda d: d["regions"].update(bad={"parts": "x"}),
        lambda d: d.update(scales=[]),
        lambda d: d.update(scales=[0]),
        lambda d: d.update(scales=[1.5]),
        lambda d: d["measurement"].update(runs_per_image=0),
        lambda d: d["measurement"].update(timeout_s=0),
        lambda d: d["image"].update(png_compress_level=10),
        lambda d: d["generation"].update(max_tokens=0),
        lambda d: d["generation"].update(max_tokens_param="max_output_tokens"),
        lambda d: d["server"].update(type="vllm"),
        lambda d: d["generation"].update(temperature="low"),
        lambda d: d["generation"].update(temperature=3),
    ],
)
def test_invalid_config_rejected(mutate, tmp_path):
    data = base_data()
    mutate(data)
    with pytest.raises(ConfigError):
        parse_config(data, root=tmp_path)


def test_stacked_region_parsed_with_rotation(tmp_path):
    data = base_data()
    data["regions"]["stack"] = {
        "parts": [
            {"x": 0, "y": 0.36, "width": 0.08, "height": 0.5, "rotate": 90},
            {"x": 0, "y": 0.66, "width": 1, "height": 0.34},
        ]
    }
    region = parse_config(data, root=tmp_path).regions[1]
    assert isinstance(region, StackedRegion)
    assert [p.rotate for p in region.parts] == [90, 0]
    assert region.parts[1].region.height == 0.34


def test_project_benchmark_config_is_valid():
    cfg = load_config(ROOT / "config" / "benchmark.yaml")
    assert [r.name for r in cfg.regions] == ["full", "dialogue_box", "dialogue_stacked"]
    assert cfg.scales == (1.0, 0.5, 0.33)
    assert cfg.expected_context_length == 8192
    assert cfg.server_type == "ollama"
    assert cfg.max_tokens_param == "max_tokens"


def test_temperature_null_means_not_sent(tmp_path):
    data = base_data()
    data["generation"]["temperature"] = None
    assert parse_config(data, root=tmp_path).temperature is None


def test_project_luna_medium_config_is_valid():
    cfg = load_config(ROOT / "config" / "benchmark-openai-luna-medium.yaml")
    assert cfg.server_type == "openai"
    assert [m.name for m in cfg.models] == ["gpt-6-luna"]
    assert cfg.reasoning_effort == "medium"
    assert cfg.temperature is None
    assert cfg.max_tokens_param == "max_completion_tokens"
    assert cfg.max_tokens == 2048


def test_project_openai_config_is_valid():
    cfg = load_config(ROOT / "config" / "benchmark-openai.yaml")
    assert cfg.server_type == "openai"
    assert cfg.api_key_env == "OPENAI_API_KEY"
    assert cfg.max_tokens_param == "max_completion_tokens"
    assert [m.name for m in cfg.models] == ["gpt-6.1-terra", "gpt-6-luna"]
    assert [r.name for r in cfg.regions] == ["dialogue_stacked"]
    assert cfg.scales == (0.5,)


def make_manifest(tmp_path, confirmed: bool, entries: list[dict]) -> Path:
    for entry in entries:
        if entry.get("create", True):
            Image.new("RGB", (4, 4)).save(tmp_path / entry["file"])
    data = {
        "confirmed_by_user": confirmed,
        "images": [{k: v for k, v in e.items() if k != "create"} for e in entries],
    }
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


ENTRIES = [
    {"file": "d1.jpg", "game": "sdr2", "screen_type": "dialogue", "use_in_benchmark": True},
    {"file": "m1.jpg", "game": "sdr2", "screen_type": "menu", "use_in_benchmark": False},
    {"file": "x1.jpg", "game": "sdr2x2", "screen_type": "dialogue", "use_in_benchmark": True},
    {"file": "d2.jpg", "game": "sdr2", "screen_type": "dialogue", "use_in_benchmark": False},
]


def test_selects_only_confirmed_sdr2_dialogue_marked_for_benchmark(tmp_path):
    images = select_benchmark_images(load_manifest(make_manifest(tmp_path, True, ENTRIES)))
    assert [i.name for i in images] == ["d1.jpg"]


def test_unconfirmed_manifest_rejected(tmp_path):
    with pytest.raises(ManifestError, match="확인"):
        select_benchmark_images(load_manifest(make_manifest(tmp_path, False, ENTRIES)))


def test_missing_image_file_rejected(tmp_path):
    entries = [{"file": "gone.jpg", "game": "sdr2", "screen_type": "dialogue", "use_in_benchmark": True, "create": False}]
    with pytest.raises(ManifestError, match="없음"):
        select_benchmark_images(load_manifest(make_manifest(tmp_path, True, entries)))


def test_missing_manifest_rejected(tmp_path):
    with pytest.raises(ManifestError):
        load_manifest(tmp_path / "none.yaml")
