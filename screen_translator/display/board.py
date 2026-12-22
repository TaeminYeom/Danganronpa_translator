"""DisplayBoard: 번역 창에 보일 줄과 상태 줄을 정한다 (BR-U1-49 ~ 57). 그리는 방법은 모른다.

U5 의 오버레이도 이 규칙을 그대로 쓴다 (AC-05-4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from screen_translator.display.messages import DisplayMessage, StatusKind, StatusUpdate
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationOutcome, Trigger

FAILED_TEXT = "(번역 실패)"
UNKNOWN_SPEAKER = "(화자 미확인)"  # `???` 는 게임에서 실제로 쓰는 이름이라 쓰지 않는다
EXTERNAL_TEXT = "외부 서버 사용 중"


@dataclass(frozen=True)
class DisplayOptions:
    lines: int = 5
    font_size: int = 32
    always_on_top: bool = True
    show_source: bool = False
    external_server: bool = False
    base_url: str = ""
    hotkey: str = "F9"
    auto_enabled: bool = False


@dataclass(frozen=True)
class DisplayLine:
    translation: str
    speaker: str = ""
    source: str = ""
    dialogue_id: int | None = None
    error_kind: ErrorKind | None = None

    @property
    def failed(self) -> bool:
        return self.error_kind is not None

    @property
    def speaker_text(self) -> str:
        """화면에 보일 화자. 모델이 이름을 주지 않았으면 그 사실을 보여 준다 (BR-U1-51)."""
        return "" if self.failed else self.speaker or UNKNOWN_SPEAKER


@dataclass(frozen=True)
class StatusLine:
    text: str
    is_error: bool = False


def _same_text(a: str, b: str) -> bool:
    """공백 · 문장 부호를 무시하고 비교. `……` 처럼 부호뿐이면 그대로 비교한다."""

    def key(text: str) -> str:
        return re.sub(r"[\W_]+", "", text) or text.strip()

    return key(a) == key(b)


class DisplayBoard:
    def __init__(self, options: DisplayOptions) -> None:
        self.options = options
        self.lines: list[DisplayLine] = []
        self._active: set[StatusKind] = set()
        self._error: tuple[ErrorKind, str] | None = None
        self._hotkey_error = ""
        self._no_dialogue = False

    def apply(self, message: DisplayMessage) -> None:
        if isinstance(message, StatusUpdate):
            self._apply_status(message)
        else:
            self._apply_outcome(message)

    # ------------------------------------------------------------------ 상태

    def _apply_status(self, update: StatusUpdate) -> None:
        if update.kind is StatusKind.SERVER_ERROR:
            if update.active:
                self._error = (update.error_kind or ErrorKind.UNAVAILABLE, update.detail)
            elif self._error is not None and self._error[0].is_server:
                self._error = None
        elif update.kind is StatusKind.HOTKEY_ERROR:
            self._hotkey_error = update.detail if update.active else ""
        elif update.active:
            self._active.add(update.kind)
            if update.kind is StatusKind.TRANSLATING:
                self._no_dialogue = False
        else:
            self._active.discard(update.kind)

    @property
    def status(self) -> StatusLine:
        """우선순위: 게임 창 찾는 중 → 모델 준비 중 → 오류 → 번역 중 → 대사 없음 → 준비됨 (BR-U1-55)."""
        if StatusKind.SEARCHING_WINDOW in self._active:
            return StatusLine("게임 창을 찾는 중")
        if StatusKind.PREPARING_MODEL in self._active:
            return StatusLine("모델 준비 중 (처음에는 몇 분 걸릴 수 있음)")
        if StatusKind.CAPTURE_ERROR in self._active:
            return StatusLine("게임 화면을 받을 수 없음, 다시 시도 중", True)
        if self._error is not None:
            return StatusLine(self._error_text(*self._error), True)
        if StatusKind.TRANSLATING in self._active:
            return StatusLine("번역 중")
        if self._no_dialogue:
            return StatusLine("대사 없음")
        if self._hotkey_error:
            return StatusLine(f"단축키 {self._hotkey_error} 를 등록할 수 없음", True)
        auto = "켜짐" if self.options.auto_enabled else "꺼짐"
        return StatusLine(f"준비됨 ({self.options.hotkey}: 지금 화면 번역, 자동 번역 {auto})")

    def _error_text(self, kind: ErrorKind, detail: str) -> str:
        if kind is ErrorKind.UNAVAILABLE:
            tail = "" if self.options.external_server else ". 켜지면 자동으로 이어집니다"
            return f"모델 서버에 연결할 수 없음 ({self.options.base_url}){tail}"
        if kind is ErrorKind.TIMEOUT:
            return f"모델 응답이 {detail}초 안에 오지 않음"
        if kind is ErrorKind.HTTP:
            return f"모델 서버 오류 ({detail})"
        return "번역 실패, 로그 확인"

    @property
    def external_text(self) -> str:
        return EXTERNAL_TEXT if self.options.external_server else ""

    # -------------------------------------------------------------------- 줄

    def _apply_outcome(self, outcome: TranslationOutcome) -> None:
        self._active.discard(StatusKind.TRANSLATING)
        if outcome.kind is OutcomeKind.FAILED:
            kind = outcome.error_kind or ErrorKind.INTERNAL
            self._error = (kind, outcome.error_detail)
            self._put_failed(outcome.job.dialogue_id, kind)
            return
        self._error = None
        if outcome.kind is OutcomeKind.EMPTY:
            self._no_dialogue = outcome.job.trigger is Trigger.MANUAL
            return
        result = outcome.result
        assert result is not None
        line = DisplayLine(
            translation=result.translation,
            speaker=result.speaker_translation or result.speaker_source,
            source=result.source,
            dialogue_id=outcome.job.dialogue_id,
        )
        index = self._find(line.dialogue_id)
        if index is None and line.dialogue_id is None and self.lines:
            last = self.lines[-1]
            if last.failed or _same_text(last.source, line.source):
                index = len(self.lines) - 1
                line = replace(line, dialogue_id=last.dialogue_id)
        self._put(line, index)

    def _put_failed(self, dialogue_id: int | None, kind: ErrorKind) -> None:
        line = DisplayLine(FAILED_TEXT, dialogue_id=dialogue_id, error_kind=kind)
        index = self._find(dialogue_id)
        if index is not None:
            if self.lines[index].failed:
                self.lines[index] = line
            return  # 이미 있는 번역은 지우지 않고 상태 줄에만 알린다 (BR-U1-52)
        if self.lines and self.lines[-1].failed:
            last = self.lines[-1]
            both_server = kind.is_server and last.error_kind is not None and last.error_kind.is_server
            if dialogue_id is None or both_server:
                index = len(self.lines) - 1
        self._put(line, index)

    def _find(self, dialogue_id: int | None) -> int | None:
        if dialogue_id is None:
            return None
        return next((i for i, line in enumerate(self.lines) if line.dialogue_id == dialogue_id), None)

    def _put(self, line: DisplayLine, index: int | None) -> None:
        if index is None:
            self.lines.append(line)
            del self.lines[: -self.options.lines]
        else:
            self.lines[index] = line
