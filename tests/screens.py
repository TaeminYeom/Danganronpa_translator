"""화면 판정 시험용 합성 화면. 실제 프로필의 자리에 글자 · 아이콘 · AUTO 를 그린다."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from screen_translator.config.store import ConfigStore

ROOT = Path(__file__).resolve().parent.parent
SETTINGS, PROFILE = ConfigStore(ROOT / "config" / "settings.yaml", ROOT / "profiles").load("sdr2")
SPEC = PROFILE.dialogue_screen
WIDTH, HEIGHT = PROFILE.capture_target.base_size
YELLOW = (255, 230, 0)


def _fill(image, area, color) -> None:
    left, top = round(area.x * WIDTH), round(area.y * HEIGHT)
    image[top : top + round(area.height * HEIGHT), left : left + round(area.width * WIDTH)] = color


def screen(text: str = "", *, icon: bool = False, auto: bool = False, dim_icon: bool = False, seed: int | None = None):
    """어두운 배경의 대사 화면. seed 를 주면 배경에 약한 잡음을 넣는다."""
    image = np.full((HEIGHT, WIDTH, 3), 30, np.uint8)
    if seed is not None:
        image += np.random.default_rng(seed).integers(0, 40, image.shape, np.uint8)
    left, top = round(SPEC.text_area.x * WIDTH) + 20, round(SPEC.text_area.y * HEIGHT) + 100
    cv2.putText(image, text, (left, top), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (245, 245, 245), 8)
    if icon:
        _fill(image, SPEC.progress_icon.area, YELLOW)
    if dim_icon:
        _fill(image, SPEC.progress_icon.area, tuple(c // 3 for c in YELLOW))
    if auto:
        _fill(image, SPEC.auto_mark.area, (60, 255, 60))
    return image
