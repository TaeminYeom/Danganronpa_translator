"""번역 작업과 결과 자료형 (domain-entities.md 3장)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from screen_translator.capture.source import Frame
from screen_translator.glossary.candidates import Candidate
from screen_translator.glossary.glossary import Mismatch
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.pipeline.last_dialogue import LastDialogue
from screen_translator.recognition.shape import PANEL


class Trigger(Enum):
    AUTO = "자동"
    MANUAL = "수동"
    IMPROVE = "수동 재번역"  # 최근 대사의 번역을 고쳐서 다시 번역 (BR-U3-100 ~ 109)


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
    dialogue_id: int | None = None  # 번역 창의 줄을 정하는 번호. 정보 화면은 음수 (BR-U4-40)
    partial: bool = False  # 대사가 나타나는 중에 수동으로 번역함
    screen_type: str = "dialogue"
    on_dialogue: bool = True  # 대사 화면으로 판정됨. 아니면 문맥 · 캐시 · 후보에 넣지 않는다 (BR-U3-32)
    panel: str = ""  # 프로필에 등록한 정보 화면의 이름
    target: LastDialogue | None = None  # IMPROVE 의 대상. 단축키를 누른 순간의 것

    @property
    def handler_key(self) -> str:
        return f"{PANEL}{self.panel}" if self.panel else self.screen_type


@dataclass(frozen=True, eq=False)
class TranslationOutcome:
    job: TranslationJob
    kind: OutcomeKind
    elapsed_s: float
    result: TranslationResult | None = None  # 화자 표기를 바꾼, 화면에 보일 결과
    error_kind: ErrorKind | None = None
    error_detail: str = ""  # TIMEOUT = 제한 시간 (초), HTTP = 상태 코드
    retried: bool = False
    waited_recovery: bool = False  # 서버 복구를 기다림 → 응답 시간 확인에서 뺌
    line_id: int | None = None  # 번역 창의 줄 번호. IMPROVE 면 바꿀 줄 (PU3-A2)
    from_cache: bool = False
    text_dropped: bool = False  # 서버가 요청 글을 버려 용어집이 적용되지 않음 (BR-U3-33)
    unchanged: bool = False  # 수동 재번역의 결과가 이전 번역과 같음
    server_failed: bool = False  # 결과는 있지만 평가 · 재번역 중에 서버 오류가 남 (PU3-R6)
    retry_count: int = 0
    reasons: tuple[str, ...] = ()
    mismatches: tuple[Mismatch, ...] = ()
    candidates: tuple[Candidate, ...] = ()

    @property
    def screen_type(self) -> str:
        """모르는 화면이었으면 모델이 가린 종류."""
        return (self.result.screen_type if self.result else "") or self.job.screen_type
