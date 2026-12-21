"""측정 결과 파일 (ReportWriter): CSV 즉시 기록 · 요약 MD · 콘솔 표.

설계 근거: BR-U0-22 · 24, NFR-U0-10 · 13 · 19 · 23 · 25, PT-R4, PT-SE3.
결과 파일에는 이미지 base64 와 API 키를 쓰지 않는다.
"""

from __future__ import annotations

import csv
import platform
import re
from dataclasses import asdict, dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Sequence

from tools.bench.records import OK, RUN_FIELDS, Run
from tools.bench.stats import CombinationSummary

LIBRARIES = ("openai", "httpx2", "pillow", "PyYAML")
BUDGET_LINE = re.compile(r"^model_budget_mb:\s*(-?\d+)\s*$", re.MULTILINE)


class CsvRunWriter:
    """측정 1회마다 한 줄을 쓰고 바로 flush (PT-R4)."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.path.open("w", encoding="utf-8-sig", newline="")
        self._writer = csv.DictWriter(self._file, fieldnames=RUN_FIELDS)
        self._writer.writeheader()
        self._file.flush()
        self.count = 0

    def write(self, run: Run) -> None:
        row = {k: ("" if v is None else v) for k, v in asdict(run).items()}
        self._writer.writerow(row)
        self._file.flush()
        self.count += 1

    def close(self) -> None:
        if not self._file.closed:
            self._file.close()

    def __enter__(self) -> "CsvRunWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


@dataclass
class ModelServerInfo:
    """모델별 서버 정보 (예열 뒤 `/api/ps`)."""

    model: str
    digest: str | None = None
    size_vram: int | None = None
    context_length: int | None = None


@dataclass
class SessionInfo:
    started_at: str
    base_url: str
    server_version: str
    settings: dict
    image_count: int
    models: list[ModelServerInfo] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    server_kind: str = "Ollama"
    stopped_reason: str = ""
    interrupted: bool = False


def library_versions() -> dict[str, str]:
    versions = {"python": platform.python_version()}
    for name in LIBRARIES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "?"
    return versions


def latest_vram_budget_mb(output_dir: Path) -> tuple[int, Path] | None:
    """가장 최근 VRAM 기록 파일의 모델 상한 (NFR-U0-13)."""
    files = sorted(Path(output_dir).glob("vram-*.md"))
    for path in reversed(files):
        match = BUDGET_LINE.search(path.read_text(encoding="utf-8"))
        if match:
            return int(match.group(1)), path
    return None


def _s(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def summary_rows(summaries: Sequence[CombinationSummary]) -> list[list[str]]:
    rows = []
    for s in summaries:
        c = s.combination
        rows.append(
            [
                c.label,
                c.model.name,
                c.region.name,
                f"{c.scale:g}",
                "통과" if s.passes_3s else ("중단" if s.aborted else "불통과"),
                _s(s.total_median_s),
                _s(s.total_p90_s),
                _s(s.total_max_s),
                _s(s.request_median_s),
                _s(s.first_token_median_s),
                _s(s.preprocess_median_s),
                str(s.ok_count),
                str(s.parse_error_count),
                str(s.timeout_count),
                str(s.server_error_count),
                str(s.reasoning_runs),
                str(s.length_finish_count),
            ]
        )
    return rows


SUMMARY_HEADER = [
    "조합", "모델", "영역", "축소", "판정",
    "소요 중앙값", "소요 p90", "소요 최대", "요청 중앙값", "첫 토큰 중앙값", "전처리 중앙값",
    "ok", "형식 오류", "시간 초과", "서버 오류", "사고 글", "잘림",
]


def _md_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    def esc(v: str) -> str:
        return str(v).replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(esc(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def console_table(summaries: Sequence[CombinationSummary]) -> str:
    header = ["조합", "영역", "축소", "판정", "소요중앙", "소요p90", "요청중앙", "ok", "형식", "초과", "서버"]
    rows = [[r[0], r[2], r[3], r[4], r[5], r[6], r[8], r[11], r[12], r[13], r[14]] for r in summary_rows(summaries)]
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)] if rows else [len(h) for h in header]
    fmt = "  ".join("{:<" + str(w) + "}" for w in widths)
    return "\n".join([fmt.format(*header)] + [fmt.format(*row) for row in rows])


def _translation_section(summary: CombinationSummary, runs: Sequence[Run]) -> str:
    label = summary.combination.label
    rows = []
    for r in runs:
        if r.combination != label or r.is_warmup or r.attempt != 1:
            continue
        if r.outcome == OK:
            rows.append([r.image, f"{r.total_s:.2f}", r.speaker_source, r.speaker_translation, r.source, r.translation])
        else:
            rows.append([r.image, f"{r.total_s:.2f}", "", "", f"({r.outcome})", r.error[:80]])
    title = f"### {label} {summary.combination.description} - 1회차 번역 결과"
    return title + "\n\n" + _md_table(["이미지", "소요(초)", "화자 원문", "화자 번역", "원문", "번역"], rows)


def write_summary_md(
    path: Path,
    session: SessionInfo,
    summaries: Sequence[CombinationSummary],
    runs: Sequence[Run],
    csv_path: Path,
    vram_budget: tuple[int, Path] | None,
) -> None:
    lines = [
        f"# 응답 시간 측정 결과 - {session.started_at}",
        "",
        "## 측정 조건",
        "",
        f"- 게임 상태: 끔 (BR-U0-15)",
        f"- 서버: {session.base_url} ({session.server_kind} {session.server_version or '?'})",
        f"- 측정 이미지: {session.image_count}장, 측정 기록 CSV: `{csv_path.name}`",
        f"- 설정: {', '.join(f'{k}={v}' for k, v in session.settings.items())}",
        f"- 실행 환경: {', '.join(f'{k} {v}' for k, v in library_versions().items())}",
    ]
    if session.interrupted:
        lines.append("- **사용자가 중단함 (Ctrl+C)**: 그때까지의 결과")
    if session.stopped_reason:
        lines.append(f"- **세션 중단**: {session.stopped_reason}")

    lines += ["", "## 모델 서버 정보 (예열 뒤)", ""]
    budget_text = f"{vram_budget[0]:,} MB (`{vram_budget[1].name}`)" if vram_budget else "VRAM 기록 없음"
    model_rows = []
    for m in session.models:
        size_mb = m.size_vram / 2**20 if m.size_vram else None
        fits = "-" if (size_mb is None or not vram_budget) else ("예" if size_mb <= vram_budget[0] else "아니오")
        model_rows.append(
            [m.model, m.digest or "?", f"{size_mb:,.0f} MB" if size_mb else "?", str(m.context_length or "?"), budget_text, fits]
        )
    lines.append(_md_table(["모델", "digest", "size_vram", "context_length", "VRAM 상한", "상한 이하"], model_rows))

    if session.warnings:
        lines += ["", "## 경고", ""] + [f"- {w}" for w in session.warnings]

    lines += [
        "",
        "## 조합별 요약",
        "",
        "판정 = 소요 시간 (전처리 + 요청) p90 ≤ 3.0초 그리고 시간 초과 0건 (BR-U0-20). 시간 단위 초. "
        "`사고 글` = 사고 글이 나온 측정 수, `잘림` = finish_reason 이 length 인 측정 수.",
        "",
        _md_table(SUMMARY_HEADER, summary_rows(summaries)),
    ]

    passing = [s for s in summaries if s.passes_3s]
    if passing:
        lines += ["", "## 통과 조합의 번역 결과 (BR-U0-23: 품질로 선택)", ""]
        for s in passing:
            lines += [_translation_section(s, runs), ""]
    else:
        fastest = sorted(
            (s for s in summaries if s.total_median_s is not None), key=lambda s: s.total_median_s
        )[:2]
        lines += ["", "## 통과 조합 없음 (BR-U0-24)", ""]
        lines.append("가장 빠른 조합의 결과입니다. NFR-01 조정 순서 (영역 자르기 → 축소 → 더 작은 모델 → 외부 엔드포인트) 에서 다음 조치를 정합니다.")
        lines.append("")
        for s in fastest:
            lines += [_translation_section(s, runs), ""]

    Path(path).write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
