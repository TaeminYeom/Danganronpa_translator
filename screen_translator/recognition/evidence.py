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
_GLYPH_NEIGHBORS = np.ones((3, 3), np.uint8)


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

    def same_glyphs(self, other: TextSignature) -> bool:
        """같은 글자의 윤곽이 1픽셀 흔들린 경우. 양쪽에 새 획이 생겼는지 확인한다."""
        a, b = (np.atleast_2d(mask).astype(np.uint8) for mask in (self.mask, other.mask))
        a_near = cv2.dilate(a, _GLYPH_NEIGHBORS)
        b_near = cv2.dilate(b, _GLYPH_NEIGHBORS)
        # 글자가 많으면 안티앨리어싱 차이도 늘어난다. 짧은 대사는 더 엄격히 비교한다.
        noise = max(2, min(16, min(cv2.countNonZero(a), cv2.countNonZero(b)) // 500))
        return cv2.countNonZero(a & (1 - b_near)) <= noise and cv2.countNonZero(b & (1 - a_near)) <= noise


@dataclass(frozen=True, eq=False)
class ScreenEvidence:
    icon_visible: bool
    auto_visible: bool
    text_present: bool
    signature: TextSignature
    name_box_visible: bool = False
    name_box_vivid_ratio: float = 0.0


class ScreenEvidenceReader:
    def __init__(self, spec: DialogueScreenSpec) -> None:
        self._spec = spec

    def read(self, image: np.ndarray) -> ScreenEvidence:
        """image: 기준 크기의 RGB 배열."""
        signature = self.text(image)
        icon_visible = self._visible(image, self._spec.progress_icon)
        auto_visible = self._visible(image, self._spec.auto_mark)
        text_present = signature.ratio >= self._spec.min_text_ratio
        name_box = self._spec.speaker_box
        name_vivid = None
        if name_box is not None and (not text_present or not (icon_visible or auto_visible)):
            name_vivid = self.vivid_ratio(image, name_box.area)
        return ScreenEvidence(
            icon_visible=icon_visible,
            auto_visible=auto_visible,
            text_present=text_present,
            signature=signature,
            name_box_visible=name_box is not None and name_vivid is not None and name_vivid >= name_box.min_vivid_ratio,
            name_box_vivid_ratio=name_vivid or 0.0,
        )

    def name_box_visible(self, image: np.ndarray) -> bool:
        """대사창형의 이름 띠가 보이는가. 대사가 나타나는 중에도 보인다."""
        return self._spec.speaker_box is not None and self._visible(image, self._spec.speaker_box)

    def text(self, image: np.ndarray) -> TextSignature:
        return TextSignature(text_mask(image, self._spec.text_area))

    @staticmethod
    def vivid_ratio(image: np.ndarray, area: RegionSpec) -> float:
        part = cut(image, area)
        high, low = part.max(axis=2), part.min(axis=2)
        return float(np.count_nonzero((high >= VIVID_MAX) & (high - low >= VIVID_SPREAD))) / high.size

    def _visible(self, image: np.ndarray, marker: MarkerSpec) -> bool:
        return self.vivid_ratio(image, marker.area) >= marker.min_vivid_ratio


def halved(image: np.ndarray, area: RegionSpec) -> np.ndarray:
    """영역을 절반으로 줄인 뒤 픽셀마다 가장 밝은 채널의 값."""
    part = cv2.resize(cut(image, area), None, fx=TEXT_SCALE, fy=TEXT_SCALE, interpolation=cv2.INTER_AREA)
    return part.max(axis=2)


def text_mask(image: np.ndarray, area: RegionSpec) -> np.ndarray:
    """글자 픽셀의 위치. 밝고, 가까이에 어두운 배경이 있는 픽셀."""
    bright = halved(image, area)
    return (bright >= TEXT_BRIGHT) & (cv2.erode(bright, _NEAR) <= TEXT_DARK)


def cut(image: np.ndarray, area: RegionSpec) -> np.ndarray:
    height, width = image.shape[:2]
    left, top, right, bottom = to_pixels(area, (width, height))
    return image[top:bottom, left:right]
