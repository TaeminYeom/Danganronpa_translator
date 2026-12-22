"""정보 화면 (메뉴 · 아이템 · 증거품) 을 알아보고, 번역할 때인지 판정한다 (U4, BR-U4-01 ~ 17, 40).

캡처 스레드만 부른다. 모델을 쓰지 않는다. 화면의 특징은 프로필에서 받는다.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import count

import cv2
import numpy as np

from screen_translator.config.models import ColorMark, PanelSpec
from screen_translator.recognition.evidence import cut
from screen_translator.recognition.shape import PANEL, DialogueShape, panel_shape

MIN_TEXT_PIXELS = 30  # 이보다 적으면 글자가 없는 화면


def color_ratio(image: np.ndarray, mark: ColorMark) -> float:
    """특징의 자리에서 정해진 색인 픽셀의 비율."""
    part = cut(image, mark.area)
    low = tuple(max(0, c - mark.tolerance) for c in mark.color)
    high = tuple(min(255, c + mark.tolerance) for c in mark.color)
    return cv2.countNonZero(cv2.inRange(part, low, high)) / (part.shape[0] * part.shape[1])


class PanelReader:
    def __init__(self, specs: tuple[PanelSpec, ...]) -> None:
        self._specs = specs

    def find(self, image: np.ndarray) -> PanelSpec | None:
        """특징이 모두 맞는 첫 번째 화면 (BR-U4-01)."""
        for spec in self._specs:
            if all(color_ratio(image, mark) >= mark.min_ratio for mark in spec.marks):
                return spec
        return None

    @staticmethod
    def shape(image: np.ndarray, spec: PanelSpec) -> DialogueShape:
        return panel_shape(image, f"{PANEL}{spec.name}", spec.text_area)


@dataclass(frozen=True, eq=False)
class Panel:
    """지금 떠 있는 정보 화면의 한 상태 (선택한 항목마다 다름)."""

    spec: PanelSpec
    visit_id: int  # 번역 창의 줄을 정하는 번호. 대사 번호와 겹치지 않게 음수
    shape: DialogueShape
    since: float  # 이 글자가 처음 보인 시각


class PanelDetector:
    def __init__(self, specs: tuple[PanelSpec, ...]) -> None:
        self._reader = PanelReader(specs)
        self._ids = count(-1, -1)
        self._now: Panel | None = None
        self._visit: tuple[str, int] | None = None  # 마지막으로 연 화면의 이름과 번호
        self._last: DialogueShape | None = None  # 마지막으로 요청한 글자
        self._failed = False  # 마지막 요청이 실패했거나 버려짐

    def look(self, image: np.ndarray, captured_at: float) -> Panel | None:
        """새 화면 1장. 정보 화면이면 지금 상태를 돌려준다."""
        spec = self._reader.find(image)
        if spec is None:
            self._leave()
            return None
        shape, now = self._reader.shape(image, spec), self._now
        if now is not None and now.spec is spec and now.shape.same_text(shape):
            return now
        if now is not None and now.spec is spec and not now.shape.text_pixels and not shape.text_pixels:
            return now
        self._leave()
        if self._visit is None or self._visit[0] != spec.name:
            self._visit = (spec.name, next(self._ids))
        self._now = Panel(spec, self._visit[1], shape, captured_at)
        return self._now

    def due(self, at: float) -> Panel | None:
        """글자가 충분히 그대로였고 아직 요청하지 않은 상태면 돌려준다. 돌려준 것은 요청한 것으로 본다."""
        now = self._now
        if now is None or now.shape.text_pixels < MIN_TEXT_PIXELS or at - now.since < now.spec.stable_s:
            return None
        if self._last is not None and self._last.same_text(now.shape):
            return None
        self.requested(now)
        return now

    def requested(self, panel: Panel) -> None:
        self._last, self._failed = panel.shape, False

    def mark_failed(self, visit_id: int) -> None:
        """다른 곳을 보고 돌아왔을 때 다시 요청하게 한다 (BR-U4-14)."""
        if self._visit is not None and self._visit[1] == visit_id:
            self._failed = True

    def forget(self) -> None:
        """다른 것을 번역함: 다시 열면 새 줄에 다시 보인다 (BR-U4-13, 40)."""
        self._last = self._visit = None
        self._failed = False

    def reset(self) -> None:
        """캡처를 새로 시작함. 마지막 요청은 기억한다."""
        self._leave()

    def _leave(self) -> None:
        self._now = None
        if self._failed:
            self._last, self._failed = None, False
