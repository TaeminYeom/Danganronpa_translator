"""번역 작업과 결과 자료형 (domain-entities.md 3장)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from screen_translator.capture.source import Frame
from screen_translator.handlers.parsing import TranslationResult


class Trigger(Enum):
    AUTO = "자동"
    MANUAL = "수동"


class OutcomeKind(Enum):
    OK = "ok"
    EMPTY = "empty"  # 대사 없음
    FAILED = "failed"


class ErrorKind(Enum):
    FORMAT = "FORMAT"
    GENERATION = "GENERATION"
    UNAVAILABLE = "UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    HTTP = "HTTP"
    INTERNAL = "INTERNAL"

    @property
    def is_server(self) -> bool:
        return self in (ErrorKind.UNAVAILABLE, ErrorKind.TIMEOUT, ErrorKind.HTTP)


@dataclass(frozen=True, eq=False)
class TranslationJob:
    job_no: int
    trigger: Trigger
    frame: Frame
    started_at: float  # 자동 = 대사가 다 나타난 시각, 수동 = 단축키를 누른 시각
    dialogue_id: int | None = None
    partial: bool = False  # 대사가 나타나는 중에 수동으로 번역함
    screen_type: str = "dialogue"


@dataclass(frozen=True, eq=False)
class TranslationOutcome:
    job: TranslationJob
    kind: OutcomeKind
    elapsed_s: float
    result: TranslationResult | None = None
    error_kind: ErrorKind | None = None
    error_detail: str = ""  # TIMEOUT = 제한 시간 (초), HTTP = 상태 코드
    retried: bool = False
    waited_recovery: bool = False  # 서버 복구를 기다림 → 응답 시간 확인에서 뺌
