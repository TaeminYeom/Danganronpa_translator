"""조합별 집계 (StatsCalculator).

설계 근거: BR-U0-19 · 20, NFR-U0-01 · 02 · 04.
- 예열 (attempt 0) 은 집계에서 뺀다
- `ok` 측정만으로 소요 시간 (`total_s` = 전처리 + 요청) 과 요청 시간의 중앙값 · nearest-rank p90 · 최대값
- `passes_3s` = total p90 ≤ 3.0초 그리고 timeout 0건
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Iterable, Sequence

from tools.bench.records import OK, PARSE_ERROR, SERVER_ERROR, TIMEOUT, Combination, Run

PASS_LIMIT_S = 3.0
CACHE_HIT_MARGIN = 10  # 입력 토큰 중 캐시 안 된 것이 이 수 이하면 "캐시 적중" 으로 봄


def median(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None


def p90_nearest_rank(values: Sequence[float]) -> float | None:
    """nearest-rank 90번째 백분위: 정렬 뒤 ceil(0.9 × n) 번째 값."""
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(0.9 * len(ordered))
    return ordered[rank - 1]


@dataclass(frozen=True)
class CombinationSummary:
    combination: Combination
    ok_count: int
    parse_error_count: int
    timeout_count: int
    server_error_count: int
    total_median_s: float | None
    total_p90_s: float | None
    total_max_s: float | None
    request_median_s: float | None
    request_p90_s: float | None
    request_max_s: float | None
    first_token_median_s: float | None
    preprocess_median_s: float | None
    reasoning_runs: int
    cache_hit_runs: int
    length_finish_count: int
    aborted: bool
    passes_3s: bool

    @property
    def measured_count(self) -> int:
        return self.ok_count + self.parse_error_count + self.timeout_count + self.server_error_count


def summarize(combination: Combination, runs: Iterable[Run], *, aborted: bool = False) -> CombinationSummary:
    measured = [r for r in runs if not r.is_warmup]
    ok = [r for r in measured if r.outcome == OK]
    totals = [r.total_s for r in ok]
    requests = [r.elapsed_s for r in ok]
    first_tokens = [r.first_token_s for r in ok if r.first_token_s is not None]
    preprocess = [r.preprocess_s for r in measured]
    timeout_count = sum(r.outcome == TIMEOUT for r in measured)
    total_p90 = p90_nearest_rank(totals)
    return CombinationSummary(
        combination=combination,
        ok_count=len(ok),
        parse_error_count=sum(r.outcome == PARSE_ERROR for r in measured),
        timeout_count=timeout_count,
        server_error_count=sum(r.outcome == SERVER_ERROR for r in measured),
        total_median_s=median(totals),
        total_p90_s=total_p90,
        total_max_s=max(totals) if totals else None,
        request_median_s=median(requests),
        request_p90_s=p90_nearest_rank(requests),
        request_max_s=max(requests) if requests else None,
        first_token_median_s=median(first_tokens),
        preprocess_median_s=median(preprocess),
        reasoning_runs=sum(1 for r in measured if (r.reasoning_chars or 0) > 0),
        cache_hit_runs=sum(
            1
            for r in measured
            if r.input_tokens and r.cached_tokens is not None and r.cached_tokens >= r.input_tokens - CACHE_HIT_MARGIN
        ),
        length_finish_count=sum(1 for r in measured if r.finish_reason == "length"),
        aborted=aborted,
        passes_3s=total_p90 is not None and total_p90 <= PASS_LIMIT_S and timeout_count == 0 and not aborted,
    )
