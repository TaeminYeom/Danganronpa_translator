"""화면 근거 읽기 시험 (BR-U1-10 ~ 12, NFR-U1-02)."""

from __future__ import annotations

import statistics
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml

from screen_translator.recognition.classifier import DIALOGUE, ScreenClassifier
from screen_translator.recognition.evidence import ScreenEvidenceReader
from tests.screens import HEIGHT, SPEC, WIDTH, screen

READER = ScreenEvidenceReader(SPEC)
SAMPLES = Path(__file__).resolve().parent.parent / "test"


@pytest.mark.parametrize(
    "options, icon, auto, text",
    [
        ({"text": "HELLO", "icon": True}, True, False, True),
        ({"text": "HELLO", "auto": True}, False, True, True),
        ({"text": "HELLO"}, False, False, True),
        ({"icon": True}, True, False, False),
        ({"text": "HELLO", "dim_icon": True}, False, False, True),  # 어둡게 가려진 아이콘
        ({}, False, False, False),
    ],
)
def test_reads_marks_and_text(options, icon, auto, text):
    seen = READER.read(screen(**options))
    assert (seen.icon_visible, seen.auto_visible, seen.text_present) == (icon, auto, text)


def test_bright_background_is_not_text():
    image = np.full((HEIGHT, WIDTH, 3), 235, np.uint8)
    assert not READER.read(image).text_present


def test_background_noise_does_not_change_text():
    a, b = (READER.text(screen("HELLO", seed=seed)) for seed in (1, 2))
    assert a.difference(b) <= SPEC.same_text_max_diff


def test_one_more_letter_is_different_but_keeps_the_rest():
    a, b, c = (READER.text(screen(text)) for text in ("HELL", "HELLO", "~~~~~~~~"))
    assert a.difference(b) > SPEC.same_text_max_diff
    assert a.lost_in(b) < 0.1 and b.lost_in(c) > SPEC.new_dialogue_min_lost


def test_reading_time_budget():
    """줄이기 (약 7ms) 와 합쳐 20ms 이하가 기준. 느린 PC 를 생각해 읽기만 넉넉히 확인한다."""
    image, spent = screen("HELLO", icon=True), []
    for _ in range(10):
        start = time.perf_counter()
        READER.read(image)
        spent.append(time.perf_counter() - start)
    assert statistics.median(spent) < 0.02


def _samples():
    for folder in ("data", "data_4k"):
        for item in yaml.safe_load((SAMPLES / folder / "manifest.yaml").read_text(encoding="utf-8"))["images"]:
            yield pytest.param(SAMPLES / folder / item["file"], item, id=f"{folder}-{item['file']}")


@pytest.mark.parametrize("path, item", list(_samples()))
def test_real_screenshots(path, item):
    """측정에 쓰는 (글자가 다 나타난) 대사만 대사 화면으로 판정한다."""
    if not path.exists():
        pytest.skip("게임 스크린샷은 저장소에 올리지 않음")
    image = cv2.cvtColor(cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    if image.shape[:2] != (HEIGHT, WIDTH):
        image = cv2.resize(image, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
    kind = ScreenClassifier().classify(READER.read(image))
    assert (kind == DIALOGUE) == (item["screen_type"] == "dialogue" and item["use_in_benchmark"])
