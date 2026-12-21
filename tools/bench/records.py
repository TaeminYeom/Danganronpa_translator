"""측정 기록 자료형: Combination, Run (domain-entities.md)."""

from __future__ import annotations

from dataclasses import dataclass, fields

from screen_translator.handlers.image_ops import Region
from tools.bench.config import ModelSpec

OK = "ok"
PARSE_ERROR = "parse_error"
TIMEOUT = "timeout"
SERVER_ERROR = "server_error"
WARMUP_ATTEMPT = 0


@dataclass(frozen=True)
class Combination:
    """측정 조합 1개 = 모델 × 영역 × 축소."""

    index: int
    model: ModelSpec
    region: Region
    scale: float

    @property
    def label(self) -> str:
        return f"C{self.index}"

    @property
    def description(self) -> str:
        return f"{self.model.name} · {self.region.name} · {self.scale:g}"


@dataclass(frozen=True)
class Run:
    """요청 1회의 측정 기록 (CSV 1줄)."""

    combination: str
    model: str
    region: str
    scale: float
    image: str
    attempt: int
    outcome: str
    preprocess_s: float
    elapsed_s: float
    total_s: float
    first_token_s: float | None = None
    input_tokens: int | None = None
    cached_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_chars: int | None = None
    finish_reason: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    image_bytes: int | None = None
    speaker_source: str = ""
    speaker_translation: str = ""
    source: str = ""
    translation: str = ""
    error: str = ""
    raw_text: str = ""

    @property
    def is_warmup(self) -> bool:
        return self.attempt == WARMUP_ATTEMPT


RUN_FIELDS = [f.name for f in fields(Run)]
