"""정보 화면 시험용 합성 화면과 정의. 색 띠와 글자를 그린다."""

from __future__ import annotations

import cv2
import numpy as np

from screen_translator.config.models import ColorMark, PanelSpec
from screen_translator.handlers.image_ops import FULL_REGION, RegionSpec
from tests.screens import HEIGHT, WIDTH, _fill

TOP, SIDE = RegionSpec("top", 0.05, 0.02, 0.4, 0.05), RegionSpec("side", 0.6, 0.02, 0.3, 0.05)
TEXT = RegionSpec("text", 0.05, 0.15, 0.9, 0.55)
GRAY, GREEN, BLUE = (167, 167, 167), (40, 160, 60), (30, 60, 200)


def spec(name="도움말", kind="menu", side=GREEN, **values) -> PanelSpec:
    return PanelSpec(name, kind, (ColorMark(TOP, GRAY), ColorMark(SIDE, side)), FULL_REGION, TEXT, **values)


HELP, ITEMS = spec(), spec("선물", "item", BLUE)


def panel_screen(*lines: str, side=GREEN, base=None):
    """위에 색 띠 둘이 있고 가운데에 글자가 있는 화면. base 를 주면 그 화면 위에 그린다."""
    image = np.full((HEIGHT, WIDTH, 3), 30, np.uint8) if base is None else base.copy()
    _fill(image, TOP, GRAY)
    _fill(image, SIDE, side)
    for number, line in enumerate(lines):
        at = (round(TEXT.x * WIDTH) + 20, round(TEXT.y * HEIGHT) + 100 + 120 * number)
        cv2.putText(image, line, at, cv2.FONT_HERSHEY_SIMPLEX, 1.6, (245, 245, 245), 5)
    return image
