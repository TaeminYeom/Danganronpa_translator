"""VRAM 기록 모드 (VramRecorder).

설계 근거: AC-07-5 측정 준비, BR-U0-26 ~ 28, NFR-U0-11 · 12.
사용자가 게임을 하는 동안 GPU 메모리 사용량을 1초 간격으로 기록하고, 모델 VRAM 상한을 계산한다.
상한 = 전체 VRAM − 기록 최대치 − 여유 (기본 24,576 − 최대 − 1,536 MB).
"""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from tools.bench.ollama_info import ServerUnreachable

NVIDIA_SMI = ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"]


class GpuQueryError(Exception):
    """nvidia-smi 를 실행하거나 출력을 읽을 수 없음."""


def parse_nvidia_smi(output: str) -> tuple[int, int]:
    """첫 GPU 줄의 (사용 MB, 전체 MB). 예: '7320, 24576'."""
    for line in output.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            return int(parts[0]), int(parts[1])
    raise GpuQueryError(f"nvidia-smi 출력을 읽을 수 없음: {output!r}")


def query_gpu(run: Callable = subprocess.run) -> tuple[int, int]:
    try:
        completed = run(NVIDIA_SMI, capture_output=True, text=True, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        raise GpuQueryError(f"nvidia-smi 실행 실패: {exc}") from exc
    if completed.returncode != 0:
        raise GpuQueryError(f"nvidia-smi 오류 (코드 {completed.returncode}): {completed.stderr.strip()}")
    return parse_nvidia_smi(completed.stdout)


def model_budget_mb(max_used_mb: int, total_mb: int = 24576, margin_mb: int = 1536) -> int:
    """BR-U0-28."""
    return total_mb - max_used_mb - margin_mb


@dataclass
class VramReport:
    started_at: str
    duration_s: float
    interval_s: float
    samples: list[tuple[float, int]] = field(default_factory=list)
    total_mb: int = 0
    max_used_mb: int = 0
    model_budget_mb: int = 0
    model_loaded_warning: str = ""
    stopped_early: bool = False
    path: Path | None = None


class VramRecorder:
    def __init__(
        self,
        info,
        *,
        query: Callable[[], tuple[int, int]] = query_gpu,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        out: Callable[[str], None] = print,
        confirm: Callable[[str], bool],
        now: Callable[[], datetime] = datetime.now,
        total_mb: int = 24576,
        margin_mb: int = 1536,
    ) -> None:
        self.info = info
        self.query = query
        self.sleep = sleep
        self.clock = clock
        self.out = out
        self.confirm = confirm
        self.now = now
        self.total_mb = total_mb
        self.margin_mb = margin_mb

    def _model_loaded_warning(self) -> str | None:
        """None = 계속, 문자열 = 경고 내용 (빈 문자열이면 경고 없음)."""
        try:
            loaded = self.info.loaded_models()
        except ServerUnreachable:
            return ""  # 서버가 꺼져 있으면 모델도 올라가 있지 않음
        if not loaded:
            return ""
        names = ", ".join(m.name for m in loaded)
        warning = f"기록 시작 때 모델이 GPU 에 올라가 있었음: {names}"
        self.out(f"경고: {warning}. 게임 · Windows 사용량만 재려면 모델을 내려야 합니다 (BR-U0-27)")
        if not self.confirm("그래도 기록할까요?"):
            return None
        return warning

    def record(self, duration_s: float, interval_s: float, output_dir: Path) -> VramReport | None:
        if not self.confirm(
            "무거운 앱 (브라우저, VS Code, 다른 AI 앱 등) 을 끄고 게임 (2560x1440) 을 실행했나요? (NFR-U0-11)"
        ):
            self.out("기록하지 않았습니다. 무거운 앱을 끄고 게임을 실행한 뒤 다시 실행해 주세요")
            return None
        warning = self._model_loaded_warning()
        if warning is None:
            self.out("기록하지 않았습니다")
            return None

        started = self.now()
        report = VramReport(
            started_at=started.isoformat(timespec="seconds"),
            duration_s=duration_s,
            interval_s=interval_s,
            model_loaded_warning=warning,
        )
        self.out(f"{duration_s:g}초 동안 {interval_s:g}초 간격으로 기록합니다. 평소처럼 게임을 해 주세요 (Ctrl+C 로 일찍 끝냄)")
        start = self.clock()
        next_at = start
        last_print = -10.0
        try:
            while True:
                elapsed = self.clock() - start
                if elapsed >= duration_s:
                    break
                used, total = self.query()
                report.samples.append((round(elapsed, 1), used))
                report.total_mb = total
                if elapsed - last_print >= 10:
                    last_print = elapsed
                    self.out(f"  {elapsed:5.0f}s  사용 {used:,} MB (최대 {max(u for _, u in report.samples):,} MB)")
                next_at += interval_s
                self.sleep(max(0.0, next_at - self.clock()))
        except KeyboardInterrupt:
            report.stopped_early = True
            self.out("일찍 끝냈습니다. 그때까지의 기록으로 계산합니다")

        if not report.samples:
            self.out("기록된 표본이 없습니다")
            return report
        report.max_used_mb = max(u for _, u in report.samples)
        total = self.total_mb or report.total_mb
        report.model_budget_mb = model_budget_mb(report.max_used_mb, total, self.margin_mb)
        report.path = Path(output_dir) / f"vram-{started.strftime('%Y%m%d-%H%M%S')}.md"
        write_vram_md(report, total, self.margin_mb)
        self.out(
            f"최대 사용 {report.max_used_mb:,} MB → 모델 VRAM 상한 {report.model_budget_mb:,} MB "
            f"(= {total:,} − {report.max_used_mb:,} − {self.margin_mb:,})\n결과: {report.path}"
        )
        return report


def write_vram_md(report: VramReport, total_mb: int, margin_mb: int) -> None:
    assert report.path is not None
    report.path.parent.mkdir(parents=True, exist_ok=True)
    used = [u for _, u in report.samples]
    lines = [
        f"# VRAM 기록 - {report.started_at}",
        "",
        "- 사용 조건: 무거운 앱 종료 상태에서 게임 실행 (NFR-U0-11, 사용자 확인)",
        f"- 기록: {len(used)}개 표본, 간격 {report.interval_s:g}초, 계획 {report.duration_s:g}초"
        + (" (일찍 끝냄)" if report.stopped_early else ""),
        f"- GPU 전체: {report.total_mb:,} MB (계산에 쓴 값 {total_mb:,} MB)",
        f"- 최소 · 평균 · 최대 사용: {min(used):,} · {sum(used) / len(used):,.0f} · {max(used):,} MB",
        f"- 모델 VRAM 상한 = {total_mb:,} − {report.max_used_mb:,} − {margin_mb:,} = **{report.model_budget_mb:,} MB** (BR-U0-28)",
    ]
    if report.model_loaded_warning:
        lines.append(f"- 경고: {report.model_loaded_warning}")
    lines += [
        "",
        "## 기계 판독용",
        "",
        "```",
        f"max_used_mb: {report.max_used_mb}",
        f"model_budget_mb: {report.model_budget_mb}",
        "```",
        "",
        "## 표본 (경과 초, 사용 MB)",
        "",
        "```",
        *[f"{t}, {u}" for t, u in report.samples],
        "```",
    ]
    report.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
