"""C07 ContextMemory: 직전 대사 보관 (BR-U2-40 ~ 47). 메모리에만 두고 번역 스레드에서만 쓴다."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace

from screen_translator.glossary.text import compact, has_letters

KEEP = 50  # N 을 늘렸을 때 바로 더 많은 대사를 넣을 수 있게 N 보다 많이 보관 (BR-U2-46)
MAX_SIZE = 20


@dataclass(frozen=True)
class ContextEntry:
    """번역이 끝난 대사 1개. speaker 는 화면에 보인 이름."""

    speaker: str
    source: str
    translation: str
    dialogue_id: int | None = None


class ContextMemory:
    def __init__(self, size: int = 3) -> None:
        self._entries: deque[ContextEntry] = deque(maxlen=KEEP)
        self.set_size(size)

    def set_size(self, size: int) -> None:
        """요청에 넣을 개수. 0 이면 넣지 않는다."""
        if not 0 <= size <= MAX_SIZE:
            raise ValueError(f"직전 대사 수는 0 ~ {MAX_SIZE}: {size}")
        self._size = size

    def add(self, entry: ContextEntry) -> None:
        """대사를 넣는다. 같은 대사가 있으면 그 자리에서 새 번역으로 바꾼다."""
        if entry.dialogue_id is not None:
            index = self._find(entry.dialogue_id)
            if index is not None:
                self._entries[index] = entry
                return
        elif self._entries and self._continues(self._entries[-1].source, entry.source):
            self._entries[-1] = replace(entry, dialogue_id=self._entries[-1].dialogue_id)
            return
        self._entries.append(entry)

    def update(self, entry: ContextEntry) -> bool:
        """이미 있는 대사의 번역만 바꾼다 (수동 재번역). 없으면 넣지 않는다."""
        index = None if entry.dialogue_id is None else self._find(entry.dialogue_id)
        if index is not None:
            self._entries[index] = entry
        return index is not None

    @staticmethod
    def _continues(before: str, after: str) -> bool:
        """같은 대사이거나, 나타나는 중에 번역한 앞부분인가. 기호뿐인 글은 앞부분으로 보지 않는다."""
        old, new = compact(before), compact(after)
        return old == new or (has_letters(old) and new.startswith(old))

    def _find(self, dialogue_id: int) -> int | None:
        return next((i for i, e in enumerate(self._entries) if e.dialogue_id == dialogue_id), None)

    def recent(self, exclude_id: int | None = None) -> list[ContextEntry]:
        """최근 N개를 오래된 것부터. 번역하려는 대사가 이미 있으면 그 앞의 N개 (BR-U2-45)."""
        entries = list(self._entries)
        index = None if exclude_id is None else self._find(exclude_id)
        if index is not None:
            entries = entries[:index]
        return entries[-self._size :] if self._size else []

    def clear(self) -> None:
        self._entries.clear()
