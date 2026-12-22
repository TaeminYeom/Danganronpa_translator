"""LastDialogue: 수동 재번역의 대상 (PU3-A1, C3, BR-U3-101).

번역 스레드가 바꾸고 단축키 스레드가 읽는다. 바꿀 수 없는 객체를 통째로 갈아 끼우므로 잠금이 필요 없다.
"""

from __future__ import annotations

from dataclasses import dataclass

from screen_translator.capture.source import Frame
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.recognition.shape import DialogueShape
from screen_translator.translation.context import ContextEntry


@dataclass(frozen=True, eq=False)
class LastDialogue:
    """번역 창의 가장 최근 대사. 화면은 메모리에만 둔다 (NFR-U3-42)."""

    line_id: int  # 번역 창에서 바꿀 줄
    frame: Frame
    result: TranslationResult  # 모델이 준 그대로의 결과
    screen_type: str = "dialogue"
    panel: str = ""
    dialogue_id: int | None = None
    partial: bool = False
    translations: tuple[str, ...] = ()  # 지금까지 나온 번역. 마지막이 지금 것
    presses: int = 0  # 수동 재번역을 끝낸 횟수
    context: tuple[ContextEntry, ...] = ()  # 이 대사 앞의 대사
    shape: DialogueShape | None = None  # 캐시에 넣는 대사일 때만
    in_context: bool = False


class LastDialogueHolder:
    def __init__(self) -> None:
        self.current: LastDialogue | None = None
