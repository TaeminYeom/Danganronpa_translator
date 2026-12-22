"""ScreenEvidenceReader: 화면 1장에서 진행 아이콘 · AUTO · 글자를 읽는다 (BR-U1-10 ~ 12).

값 (자리, 비율) 은 프로필에서 받는다. 게임 이름 · 좌표는 여기에 두지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from screen_translator.config.models import DialogueScreenSpec, MarkerSpec
from screen_translator.handlers.image_ops import RegionSpec, to_pixels

# 선명한 픽셀: 가장 밝은 채널이 밝고, 채널 사이 차이가 큼
VIVID_MAX = 200
VIVID_SPREAD = 150
# 글자 픽셀: 밝고, 가까이에 어두운 배경이 있음. 절반으로 줄인 글자 영역에서 본다
TEXT_SCALE = 0.5
TEXT_BRIGHT = 190
TEXT_DARK = 110
_NEAR = np.ones((15, 15), np.uint8)


@dataclass(frozen=True, eq=False)
class TextSignature:
    """글자 영역에서 배경을 뺀 글자 모양. mask = 글자 픽셀의 위치."""

    mask: np.ndarray

    @property
    def ratio(self) -> float:
        return float(np.count_nonzero(self.mask)) / self.mask.size

    def difference(self, other: TextSignature) -> float:
        """두 화면에서 서로 다른 글자 픽셀의 비율 (글자 영역 전체 기준)."""
        return float(np.count_nonzero(self.mask != other.mask)) / self.mask.size

    def lost_in(self, later: TextSignature) -> float:
        """이 글자 가운데 나중 화면에서 사라진 비율 (이 글자 기준)."""
        own = np.count_nonzero(self.mask)
        return float(np.count_nonzero(self.mask & ~later.mask)) / own if own else 0.0


@dataclass(frozen=True, eq=False)
class ScreenEvidence:
    icon_visible: bool
    auto_visible: bool
    text_present: bool
    signature: TextSignature


class ScreenEvidenceReader:
    def __init__(self, spec: DialogueScreenSpec) -> None:
        self._spec = spec

    def read(self, image: np.ndarray) -> ScreenEvidence:
        """image: 기준 크기의 RGB 배열."""
        signature = self.text(image)
        return ScreenEvidence(
            icon_visible=self._visible(image, self._spec.progress_icon),
            auto_visible=self._visible(image, self._spec.auto_mark),
            text_present=signature.ratio >= self._spec.min_text_ratio,
            signature=signature,
        )

    def text(self, image: np.ndarray) -> TextSignature:
        area = _cut(image, self._spec.text_area)
        area = cv2.resize(area, None, fx=TEXT_SCALE, fy=TEXT_SCALE, interpolation=cv2.INTER_AREA)
        bright = area.max(axis=2)
        darkest_near = cv2.erode(bright, _NEAR)
        return TextSignature((bright >= TEXT_BRIGHT) & (darkest_near <= TEXT_DARK))

    @staticmethod
    def vivid_ratio(image: np.ndarray, area: RegionSpec) -> float:
        part = _cut(image, area)
        high, low = part.max(axis=2), part.min(axis=2)
        return float(np.count_nonzero((high >= VIVID_MAX) & (high - low >= VIVID_SPREAD))) / high.size

    def _visible(self, image: np.ndarray, marker: MarkerSpec) -> bool:
        return self.vivid_ratio(image, marker.area) >= marker.min_vivid_ratio


def _cut(image: np.ndarray, area: RegionSpec) -> np.ndarray:
    height, width = image.shape[:2]
    left, top, right, bottom = to_pixels(area, (width, height))
    return image[top:bottom, left:right]
