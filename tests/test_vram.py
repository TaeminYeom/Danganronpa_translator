"""VRAM 기록 모드 시험 (BR-U0-26 ~ 28, NFR-U0-11 · 12): GPU 없이."""

from __future__ import annotations

import subprocess
from datetime import datetime

import pytest

from tests.fakes import FakeOllamaInfo
from tools.bench.ollama_info import LoadedModel
from tools.bench.report import latest_vram_budget_mb
from tools.bench.vram import (
    GpuQueryError,
    VramRecorder,
    model_budget_mb,
    parse_nvidia_smi,
    query_gpu,
)


def test_parse_nvidia_smi_first_gpu():
    assert parse_nvidia_smi("7320, 24576\n") == (7320, 24576)
    assert parse_nvidia_smi("garbage\n 8000, 24576\n100, 8192") == (8000, 24576)


@pytest.mark.parametrize("text", ["", "N/A, N/A", "abc"])
def test_parse_nvidia_smi_rejects_bad_output(text):
    with pytest.raises(GpuQueryError):
        parse_nvidia_smi(text)


def test_query_gpu_reports_missing_tool():
    def missing(*args, **kwargs):
        raise FileNotFoundError("nvidia-smi")

    with pytest.raises(GpuQueryError):
        query_gpu(run=missing)


def test_query_gpu_nonzero_exit():
    def failing(*args, **kwargs):
        return subprocess.CompletedProcess(args, 9, stdout="", stderr="no device")

    with pytest.raises(GpuQueryError):
        query_gpu(run=failing)


def test_budget_formula():
    assert model_budget_mb(10000) == 24576 - 10000 - 1536


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.0)


def make_recorder(tmp_path, *, readings, answers, loaded=()):
    clock = FakeClock()
    values = iter(readings)
    lines: list[str] = []
    answers = list(answers)
    recorder = VramRecorder(
        FakeOllamaInfo(loaded=loaded),
        query=lambda: (next(values), 24576),
        sleep=clock.sleep,
        clock=clock,
        out=lines.append,
        confirm=lambda prompt: answers.pop(0),
        now=lambda: datetime(2026, 12, 21, 13, 0, 0),
    )
    return recorder, lines


def test_records_samples_and_writes_budget(tmp_path):
    recorder, _ = make_recorder(tmp_path, readings=[9000, 10500, 9800, 9900, 9700], answers=[True])
    report = recorder.record(duration_s=5, interval_s=1, output_dir=tmp_path)

    assert len(report.samples) == 5
    assert report.max_used_mb == 10500
    assert report.model_budget_mb == 24576 - 10500 - 1536
    text = report.path.read_text(encoding="utf-8")
    assert "무거운 앱 종료" in text
    assert latest_vram_budget_mb(tmp_path) == (report.model_budget_mb, report.path)


def test_not_confirmed_heavy_apps_closed_records_nothing(tmp_path):
    recorder, lines = make_recorder(tmp_path, readings=[], answers=[False])
    assert recorder.record(5, 1, tmp_path) is None
    assert not list(tmp_path.glob("vram-*.md"))


def test_loaded_model_warns_and_can_cancel(tmp_path):
    loaded = [LoadedModel("big-model", 18_000_000_000, 8192, None)]
    recorder, lines = make_recorder(tmp_path, readings=[], answers=[True, False], loaded=loaded)
    assert recorder.record(5, 1, tmp_path) is None
    assert any("big-model" in line for line in lines)


def test_loaded_model_warning_kept_in_report_when_continued(tmp_path):
    loaded = [LoadedModel("big-model", 18_000_000_000, 8192, None)]
    recorder, _ = make_recorder(tmp_path, readings=[20000] * 3, answers=[True, True], loaded=loaded)
    report = recorder.record(3, 1, tmp_path)
    assert "big-model" in report.path.read_text(encoding="utf-8")


def test_keyboard_interrupt_stops_early_and_still_reports(tmp_path):
    def readings():
        yield 9000
        yield 9500
        raise KeyboardInterrupt

    gen = readings()
    clock = FakeClock()
    recorder = VramRecorder(
        FakeOllamaInfo(),
        query=lambda: (next(gen), 24576),
        sleep=clock.sleep,
        clock=clock,
        out=lambda s: None,
        confirm=lambda p: True,
        now=lambda: datetime(2026, 12, 21, 13, 0, 0),
    )
    report = recorder.record(600, 1, tmp_path)
    assert report.stopped_early is True
    assert report.max_used_mb == 9500
    assert "일찍 끝냄" in report.path.read_text(encoding="utf-8")
