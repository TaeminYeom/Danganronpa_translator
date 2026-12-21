"""BenchmarkRunner 시험 (BR-U0-14 ~ 22, NFR-U0-05 · 06 · 15 · 16, PT-R3 · R4 · SE1): 서버 · GPU 없이."""

from __future__ import annotations

import csv
from datetime import datetime
from itertools import count
from pathlib import Path

import pytest
from PIL import Image

from screen_translator.handlers.image_ops import FULL_REGION, RegionSpec
from screen_translator.translation.model_client import ModelGenerationError, ModelTimeout, ModelUnavailable
from tests.fakes import FakeModelClient, FakeOllamaInfo, ok_response
from tools.bench.config import parse_config
from tools.bench.manifest import BenchmarkImage
from tools.bench.ollama_info import ExternalServerInfo, LoadedModel
from tools.bench.runner import BenchmarkRunner


def make_config(
    tmp_path: Path,
    *,
    base_url="http://127.0.0.1:11501/v1",
    runs=3,
    scales=(1.0,),
    regions=None,
    models=("m1",),
    server_type="ollama",
    generation=None,
):
    return parse_config(
        {
            "server": {"base_url": base_url, "type": server_type, "expected_context_length": 8192},
            "generation": generation or {},
            "models": [{"name": m} for m in models],
            "regions": regions or {"full": {"x": 0, "y": 0, "width": 1, "height": 1}},
            "scales": list(scales),
            "measurement": {"runs_per_image": runs},
            "paths": {"output_dir": str(tmp_path / "out")},
        },
        root=tmp_path,
    )


def make_images(n: int) -> list[BenchmarkImage]:
    return [BenchmarkImage(Path(f"img{i}.jpg"), "sdr2", "dialogue", True) for i in range(1, n + 1)]


def make_runner(tmp_path, client, *, info=None, images=3, confirm=lambda _: False, client_factory=None, **cfg):
    config = make_config(tmp_path, **cfg)
    lines: list[str] = []
    runner = BenchmarkRunner(
        config,
        make_images(images),
        client_factory=client_factory or (lambda model: client),
        info=info or FakeOllamaInfo(loaded=[LoadedModel("m1", 18_557_813_389, 8192, None)]),
        out=lines.append,
        confirm=confirm,
        clock=(lambda c=count(): next(c) * 0.01),
        now=lambda: datetime(2026, 12, 21, 12, 0, 0),
        load_image=lambda path: Image.new("RGB", (64, 36)),
    )
    return runner, lines


def csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def test_order_is_warmup_then_round_robin_by_attempt(tmp_path):
    client = FakeModelClient(lambda i: ok_response())
    runner, _ = make_runner(tmp_path, client)
    result = runner.run()

    order = [(r.attempt, r.image) for r in result.runs]
    assert order == [
        (0, "img1.jpg"),
        (1, "img1.jpg"), (1, "img2.jpg"), (1, "img3.jpg"),
        (2, "img1.jpg"), (2, "img2.jpg"), (2, "img3.jpg"),
        (3, "img1.jpg"), (3, "img2.jpg"), (3, "img3.jpg"),
    ]
    # 연달아 같은 이미지가 가지 않음 (예열 → 1회차 첫 이미지 제외)
    measured = [img for att, img in order if att > 0]
    assert all(a != b for a, b in zip(measured, measured[1:]))


def test_warmup_uses_long_timeout_and_measurement_short(tmp_path):
    client = FakeModelClient(lambda i: ok_response())
    runner, _ = make_runner(tmp_path, client)
    runner.run()
    timeouts = [t for _, _, t in client.calls]
    assert timeouts[0] == 300.0
    assert set(timeouts[1:]) == {60.0}


def test_csv_has_every_run_and_summary_excludes_warmup(tmp_path):
    client = FakeModelClient(lambda i: ok_response(elapsed_s=50.0 if i == 0 else 1.0))
    runner, _ = make_runner(tmp_path, client)
    result = runner.run()

    rows = csv_rows(result.csv_path)
    assert len(rows) == 10
    assert rows[0]["attempt"] == "0"
    summary = result.summaries[0]
    assert summary.ok_count == 9
    assert summary.total_max_s < 2.0
    assert summary.passes_3s is True
    md = result.md_path.read_text(encoding="utf-8")
    assert "게임 상태: 끔" in md and "통과 조합의 번역 결과" in md and "우사미" in md
    assert "base64" not in md


def test_three_consecutive_server_failures_abort_combination_then_continue(tmp_path):
    def script(i):
        return ModelUnavailable("down") if 1 <= i <= 3 else ok_response()

    client = FakeModelClient(script)
    info = FakeOllamaInfo(alive_after_failures=True)
    runner, lines = make_runner(tmp_path, client, info=info, scales=(1.0, 0.5))
    result = runner.run()

    c1 = [r for r in result.runs if r.combination == "C1"]
    assert len(c1) == 4  # 예열 + 실패 3회 후 중단
    assert result.summaries[0].aborted is True
    assert info.alive_checks == 1
    assert any(r.combination == "C2" for r in result.runs)  # 서버가 살아 있으면 다음 조합 진행
    assert not result.stopped_reason


def test_session_stops_when_server_dead_after_failures(tmp_path):
    client = FakeModelClient(lambda i: ok_response() if i == 0 else ModelUnavailable("down"))
    info = FakeOllamaInfo(alive_after_failures=False)
    runner, _ = make_runner(tmp_path, client, info=info, scales=(1.0, 0.5))
    result = runner.run()

    assert result.stopped_reason
    assert not any(r.combination == "C2" for r in result.runs)
    assert len(csv_rows(result.csv_path)) == 4
    assert "세션 중단" in result.md_path.read_text(encoding="utf-8")


def test_success_resets_consecutive_failures(tmp_path):
    seq = [ok_response(), ModelUnavailable("x"), ModelUnavailable("x"), ok_response(),
           ModelUnavailable("x"), ModelUnavailable("x")] + [ok_response()] * 10
    client = FakeModelClient(seq)
    runner, _ = make_runner(tmp_path, client)
    result = runner.run()
    assert result.summaries[0].aborted is False
    assert len(result.runs) == 10


def test_timeout_and_parse_error_are_recorded_and_measurement_continues(tmp_path):
    seq = [ok_response(), ModelTimeout("slow"), ok_response(text="not json")] + [ok_response()] * 7
    runner, _ = make_runner(tmp_path, FakeModelClient(seq))
    result = runner.run()
    outcomes = [r.outcome for r in result.runs]
    assert outcomes[1:3] == ["timeout", "parse_error"]
    assert result.runs[2].raw_text == "not json"
    assert result.summaries[0].passes_3s is False  # 시간 초과 1건


def test_server_missing_does_not_start(tmp_path):
    runner, lines = make_runner(tmp_path, FakeModelClient([]), info=FakeOllamaInfo(alive=False))
    result = runner.run()
    assert result.started is False
    assert not (tmp_path / "out").exists()


def test_remote_url_requires_confirmation(tmp_path):
    runner, lines = make_runner(
        tmp_path, FakeModelClient(lambda i: ok_response()), base_url="https://api.example.com/v1", confirm=lambda _: False
    )
    result = runner.run()
    assert result.started is False
    assert any("외부로 전송" in line for line in lines)

    runner, _ = make_runner(
        tmp_path, FakeModelClient(lambda i: ok_response()), base_url="https://api.example.com/v1", confirm=lambda _: True
    )
    assert runner.run().started is True


def test_external_openai_server_skips_ollama_queries_and_sends_completion_param(tmp_path):
    client = FakeModelClient(lambda i: ok_response())
    runner, lines = make_runner(
        tmp_path,
        client,
        base_url="https://api.example.com/v1",
        server_type="openai",
        generation={"max_tokens_param": "max_completion_tokens"},
        info=ExternalServerInfo(),
        models=("a", "b"),
        confirm=lambda _: True,
    )
    result = runner.run()

    assert result.started is True
    assert {r.outcome for r in result.runs} == {"ok"}
    assert {options.max_tokens_param for _, options, _ in client.calls} == {"max_completion_tokens"}
    assert not any("VRAM 에서 내렸습니다" in line for line in lines)
    md = result.md_path.read_text(encoding="utf-8")
    assert "OpenAI 호환 외부 서버" in md
    assert "max_tokens_param=max_completion_tokens" in md


def test_context_length_mismatch_warns(tmp_path):
    info = FakeOllamaInfo(loaded=[LoadedModel("m1", 1, 32768, None)])
    runner, _ = make_runner(tmp_path, FakeModelClient(lambda i: ok_response()), info=info)
    result = runner.run()
    assert "context_length 32768" in result.md_path.read_text(encoding="utf-8")


def test_keyboard_interrupt_keeps_partial_results(tmp_path):
    seq = [ok_response(), ok_response(), KeyboardInterrupt()]
    runner, _ = make_runner(tmp_path, FakeModelClient(seq))
    result = runner.run()
    assert result.interrupted is True
    assert len(csv_rows(result.csv_path)) == 2
    assert "사용자가 중단" in result.md_path.read_text(encoding="utf-8")


def test_combination_filter_and_count(tmp_path):
    regions = {
        "full": {"x": 0, "y": 0, "width": 1, "height": 1},
        "dialogue_box": {"x": 0, "y": 0.6, "width": 1, "height": 0.4},
    }
    runner, _ = make_runner(tmp_path, FakeModelClient(lambda i: ok_response()), regions=regions, scales=(1.0, 0.5))
    assert len(runner.combinations()) == 4
    chosen = runner.combinations(regions=["dialogue_box"], scales=[0.5])
    assert [(c.region.name, c.scale) for c in chosen] == [("dialogue_box", 0.5)]


def test_single_image_warns_about_cache(tmp_path):
    runner, _ = make_runner(tmp_path, FakeModelClient(lambda i: ok_response()), images=1)
    result = runner.run()
    assert "캐시" in result.md_path.read_text(encoding="utf-8")


def test_vram_budget_comparison_in_report(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "vram-20261221-110000.md").write_text("model_budget_mb: 12000\n", encoding="utf-8")
    runner, _ = make_runner(tmp_path, FakeModelClient(lambda i: ok_response()))
    md = runner.run().md_path.read_text(encoding="utf-8")
    assert "12,000 MB" in md and "아니오" in md  # 17,698 MB > 12,000 MB


def test_every_request_gets_a_distinct_tag(tmp_path):
    client = FakeModelClient(lambda i: ok_response())
    runner, _ = make_runner(tmp_path, client)
    runner.run()
    tags = [messages[0].text.rsplit("request id: ", 1)[1] for messages, _, _ in client.calls]
    assert len(tags) == 10 and len(set(tags)) == 10


def test_cache_hits_are_counted_and_warned(tmp_path):
    from dataclasses import replace

    cached = replace(ok_response(), input_tokens=722, cached_tokens=718)
    runner, _ = make_runner(tmp_path, FakeModelClient(lambda i: cached))
    result = runner.run()
    assert result.summaries[0].cache_hit_runs == 9  # 예열 제외
    assert "캐시에 적중" in result.md_path.read_text(encoding="utf-8")


def test_generation_error_is_recorded_as_server_error(tmp_path):
    seq = [ok_response(), ModelGenerationError("token repeat limit reached")] + [ok_response()] * 8
    runner, _ = make_runner(tmp_path, FakeModelClient(seq))
    result = runner.run()
    assert result.runs[1].outcome == "server_error"
    assert "token repeat limit" in result.runs[1].error
    assert result.runs[2].outcome == "ok"


# --- 측정 전 VRAM 비우기 (다른 모델이 올라가 있으면 결과가 느려짐) --------------------


def loading_client_factory(info: FakeOllamaInfo):
    """요청을 받으면 그 모델이 VRAM 에 올라간 것처럼 info.loaded 에 더하는 가짜 클라이언트들."""

    def factory(model):
        def respond(i):
            if all(m.name != model.name for m in info.loaded):
                info.loaded.append(LoadedModel(model.name, 1_000, 8192, None))
            return ok_response()

        return FakeModelClient(respond)

    return factory


def test_model_loaded_by_this_session_is_unloaded_before_next_model(tmp_path):
    info = FakeOllamaInfo(loaded=[])
    runner, lines = make_runner(
        tmp_path, None, info=info, models=("m1", "m2"), client_factory=loading_client_factory(info)
    )
    result = runner.run()
    assert info.unloaded == ["m1"]  # m2 측정 전에 m1 내림, 확인 없이
    assert any("m1 을 VRAM 에서 내렸습니다" in line for line in lines)
    assert "다른 모델" not in result.md_path.read_text(encoding="utf-8")


def test_user_loaded_model_is_kept_and_warned_without_confirmation(tmp_path):
    info = FakeOllamaInfo(loaded=[LoadedModel("user-model", 5 * 2**30, 8192, None)])
    runner, lines = make_runner(tmp_path, None, info=info, client_factory=loading_client_factory(info))
    result = runner.run()
    assert info.unloaded == []
    assert any("user-model (5,120 MB)" in line for line in lines)
    assert "다른 모델이 VRAM 에 올라가 있는 상태로 측정함" in result.md_path.read_text(encoding="utf-8")


def test_user_loaded_model_is_unloaded_after_confirmation(tmp_path):
    info = FakeOllamaInfo(loaded=[LoadedModel("user-model", 1, 8192, None)])
    asked: list[str] = []
    runner, _ = make_runner(
        tmp_path, None, info=info, client_factory=loading_client_factory(info),
        confirm=lambda prompt: asked.append(prompt) or True,
    )
    runner.run()
    assert info.unloaded == ["user-model"]
    assert len(asked) == 1


def test_target_model_already_loaded_is_not_touched(tmp_path):
    info = FakeOllamaInfo(loaded=[LoadedModel("m1", 1, 8192, None)])
    runner, _ = make_runner(tmp_path, FakeModelClient(lambda i: ok_response()), info=info)
    runner.run()
    assert info.unloaded == []


def test_unload_failure_is_warned_in_report(tmp_path):
    info = FakeOllamaInfo(loaded=[])
    info.stuck = {"m1"}
    runner, _ = make_runner(
        tmp_path, None, info=info, models=("m1", "m2"), client_factory=loading_client_factory(info)
    )
    md = runner.run().md_path.read_text(encoding="utf-8")
    assert "m1 을 내리지 못한 상태로 측정함" in md
