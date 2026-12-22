"""DisplayBoard: 번역 창에 보일 줄과 상태 줄을 정한다 (BR-U1-49 ~ 57). 그리는 방법은 모른다.

U5 의 오버레이도 이 규칙을 그대로 쓴다 (AC-05-4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from screen_translator.display.messages import DisplayMessage, OptionsUpdate, StatusKind, StatusUpdate, ToggleSource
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
    hotkey: str = "F9"  # 지금 화면 번역
    improve_hotkey: str = "Shift+F9"
    auto_hotkey: str = "F8"
    source_hotkey: str = "F10"
    auto_enabled: bool = False


@dataclass(frozen=True)
class DisplayLine:
    translation: str
    speaker: str = ""
    source: str = ""
    dialogue_id: int | None = None
    error_kind: ErrorKind | None = None
    screen_type: str = "dialogue"
    line_id: int | None = None  # 수동 재번역이 바꿀 줄을 찾는 번호 (PU3-A2)

    @property
    def failed(self) -> bool:
        return self.error_kind is not None

    @property
    def speaker_text(self) -> str:
        """화면에 보일 화자. 대사에 이름이 없으면 그 사실을 보여 준다 (BR-U1-51). 정보 화면에는 없다."""
        return "" if self.failed or self.screen_type != "dialogue" else self.speaker or UNKNOWN_SPEAKER


@dataclass(frozen=True)
class StatusLine:
    text: str
    is_error: bool = False
    short: str = ""  # 한 줄에 들어가지 않을 때 대신 보일 글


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
        self._config_error = ""
        self._no_dialogue = False
        self._nothing_to_fix = False
        self._text_dropped = False

    def apply(self, message: DisplayMessage) -> None:
        if isinstance(message, StatusUpdate):
            self._apply_status(message)
        elif isinstance(message, OptionsUpdate):
            self.options = replace(self.options, **message.changes)
            self._trim()
        elif isinstance(message, ToggleSource):
            self.options = replace(self.options, show_source=not self.options.show_source)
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
        elif update.kind is StatusKind.CONFIG_ERROR:
            self._config_error = update.detail if update.active else ""
        elif update.active:
            self._active.add(update.kind)
            if update.kind is StatusKind.TRANSLATING:
                self._no_dialogue = self._nothing_to_fix = False
        else:
            self._active.discard(update.kind)

    @property
    def status(self) -> StatusLine:
        """위에 있는 것을 먼저 보인다 (BR-U1-55, U3 frontend-components.md 3장)."""
        if StatusKind.SEARCHING_WINDOW in self._active:
            return StatusLine("게임 창을 찾는 중")
        if StatusKind.PREPARING_MODEL in self._active:
            return StatusLine("모델 준비 중 (처음에는 몇 분 걸릴 수 있음)")
        if StatusKind.CAPTURE_ERROR in self._active:
            return StatusLine("게임 화면을 받을 수 없음, 다시 시도 중", True)
        if self._error is not None and self._error[0].is_server:
            return StatusLine(self._error_text(*self._error), True)
        if self._text_dropped:
            return StatusLine("용어집이 적용되지 않음: 서버의 문맥 한도를 확인해 주세요", True)
        if self._error is not None:
            return StatusLine(self._error_text(*self._error), True)
        if self._config_error:
            return StatusLine(f"설정 오류, 이전 값 사용 중: {self._config_error}", True)
        if StatusKind.STORAGE_ERROR in self._active:
            return StatusLine("번역 기록을 저장할 수 없음, 로그 확인", True)
        if StatusKind.TRANSLATING in self._active:
            return StatusLine("번역 중")
        if self._no_dialogue:
            return StatusLine("대사 없음")
        if self._nothing_to_fix:
            return StatusLine("고칠 곳을 찾지 못함, 한 번 더 누르면 다른 표현으로 번역")
        if self._hotkey_error:
            return StatusLine(f"단축키 {self._hotkey_error} 를 등록할 수 없음", True)
        keys = self.options
        return StatusLine(
            f"준비됨 ({keys.hotkey}: 지금 화면 번역, {keys.improve_hotkey}: 고쳐서 다시 번역, "
            f"{keys.auto_hotkey}: 자동 번역, {keys.source_hotkey}: 원문)",
            short="준비됨",
        )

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

    @property
    def auto_text(self) -> str:
        """자동 번역 상태. 다른 상태와 상관없이 항상 보인다 (BR-U3-06)."""
        return "자동 번역 켜짐" if self.options.auto_enabled else "자동 번역 꺼짐"

    # -------------------------------------------------------------------- 줄

    def _apply_outcome(self, outcome: TranslationOutcome) -> None:
        self._active.discard(StatusKind.TRANSLATING)
        self._no_dialogue = self._nothing_to_fix = False
        if not outcome.from_cache and (outcome.error_kind is None or not outcome.error_kind.is_server):
            self._text_dropped = outcome.text_dropped  # 서버가 답한 요청으로만 판단한다
        improve = outcome.job.trigger is Trigger.IMPROVE
        if outcome.kind is OutcomeKind.FAILED:
            kind = outcome.error_kind or ErrorKind.INTERNAL
            self._error = (kind, outcome.error_detail)
            if improve:
                return  # 이전 번역을 유지하고 상태 줄에만 알린다 (BR-U3-105)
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
            screen_type=outcome.screen_type,
            line_id=outcome.line_id,
        )
        if improve:
            self._improve(line, unchanged=outcome.unchanged)
            return
        index = self._find(line.dialogue_id)
        if index is None and line.dialogue_id is None and self.lines:
            last = self.lines[-1]
            if last.failed or _same_text(last.source, line.source):
                index = len(self.lines) - 1
                line = replace(line, dialogue_id=last.dialogue_id)
        self._put(line, index)

    def _improve(self, line: DisplayLine, *, unchanged: bool) -> None:
        """수동 재번역: 번호가 같은 줄만 바꾼다. 이미 지워진 줄은 되살리지 않는다 (BR-U3-104)."""
        self._nothing_to_fix = unchanged
        for index, old in enumerate(self.lines):
            if not unchanged and old.line_id is not None and old.line_id == line.line_id:
                self.lines[index] = replace(line, dialogue_id=old.dialogue_id)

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
            self._trim()
        else:
            self.lines[index] = line

    def _trim(self) -> None:
        del self.lines[: -self.options.lines]
