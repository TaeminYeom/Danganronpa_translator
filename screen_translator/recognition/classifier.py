"""C04 ScreenClassifier: 대사 화면인지 가린다 (BR-U1-13). 메뉴 · 아이템 · 증거품은 `panels.py` 가 먼저 가린다."""

from __future__ import annotations

from screen_translator.recognition.evidence import ScreenEvidence

DIALOGUE = "dialogue"
UNKNOWN = "unknown"


class ScreenClassifier:
    def classify(self, evidence: ScreenEvidence) -> str:
        marked = evidence.icon_visible or evidence.auto_visible
        return DIALOGUE if marked and evidence.text_present else UNKNOWN
