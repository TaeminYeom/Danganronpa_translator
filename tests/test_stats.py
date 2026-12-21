"""StatsCalculator 시험 (BR-U0-19 · 20)."""

from __future__ import annotations

import pytest

from screen_translator.handlers.image_ops import FULL_REGION
from tools.bench.config import ModelSpec
from tools.bench.records import OK, PARSE_ERROR, SERVER_ERROR, TIMEOUT, Combination, Run
from tools.bench.stats import median, p90_nearest_rank, summarize

COMBO = Combination(1, ModelSpec("m"), FULL_REGION, 1.0)


def run(total: float, outcome: str = OK, attempt: int = 1, pre: float = 0.1, reasoning: int = 0, finish="stop") -> Run:
    return Run(
        combination="C1", model="m", region="full", scale=1.0, image="a.jpg", attempt=attempt,
        outcome=outcome, preprocess_s=pre, elapsed_s=total - pre, total_s=total,
        reasoning_chars=reasoning, finish_reason=finish,
    )


def test_median_and_empty():
    assert median([3, 1, 2]) == 2
    assert median([1, 2, 3, 4]) == 2.5
    assert median([]) is None


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([1.0], 1.0),
        (list(range(1, 11)), 9),  # ceil(9.0) = 9번째
        (list(range(1, 12)), 10),  # ceil(9.9) = 10번째
        ([5, 1, 4, 2, 3], 5),  # ceil(4.5) = 5번째
        ([], None),
    ],
)
def test_p90_nearest_rank(values, expected):
    assert p90_nearest_rank(values) == expected


def test_warmup_is_excluded_and_counts_by_outcome():
    runs = [
        run(50.0, attempt=0),
        run(1.0),
        run(2.0),
        run(2.5, outcome=PARSE_ERROR),
        run(9.0, outcome=SERVER_ERROR),
    ]
    s = summarize(COMBO, runs)
    assert (s.ok_count, s.parse_error_count, s.timeout_count, s.server_error_count) == (2, 1, 0, 1)
    assert s.total_max_s == 2.0  # 예열 50초 · 실패 측정은 시간 집계에서 빠짐
    assert s.measured_count == 4


def test_pass_boundary_exactly_three_seconds():
    assert summarize(COMBO, [run(3.0)] * 10).passes_3s is True
    assert summarize(COMBO, [run(3.0)] * 9 + [run(3.01)]).passes_3s is True  # p90 = 9번째 = 3.0
    assert summarize(COMBO, [run(3.0)] * 8 + [run(3.01)] * 2).passes_3s is False


def test_any_timeout_fails():
    s = summarize(COMBO, [run(1.0)] * 9 + [run(60.0, outcome=TIMEOUT)])
    assert s.total_p90_s == 1.0
    assert s.passes_3s is False


def test_judgement_uses_total_including_preprocess():
    # 요청 2.8초 + 전처리 0.3초 = 3.1초 → 불통과
    s = summarize(COMBO, [run(3.1, pre=0.3)] * 10)
    assert s.request_p90_s == pytest.approx(2.8)
    assert s.passes_3s is False


def test_no_ok_runs_fail_and_aborted_fail():
    assert summarize(COMBO, [run(1.0, outcome=PARSE_ERROR)] * 3).passes_3s is False
    assert summarize(COMBO, [run(1.0)] * 3, aborted=True).passes_3s is False


def test_reasoning_and_length_counts():
    s = summarize(COMBO, [run(1.0, reasoning=10), run(1.0, finish="length"), run(1.0)])
    assert s.reasoning_runs == 1
    assert s.length_finish_count == 1


def test_cache_hit_detection_margin():
    from dataclasses import replace

    runs = [
        replace(run(1.0), input_tokens=722, cached_tokens=718),  # 적중
        replace(run(1.0), input_tokens=722, cached_tokens=0),
        replace(run(1.0), input_tokens=722, cached_tokens=None),
        replace(run(1.0, attempt=0), input_tokens=722, cached_tokens=722),  # 예열 제외
    ]
    assert summarize(COMBO, runs).cache_hit_runs == 1
