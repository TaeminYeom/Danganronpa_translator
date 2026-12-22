"""대사 모양 시험 (AC-16-3, BR-U3-10 ~ 12, 28, PU3-C1, T2)."""

from __future__ import annotations

import itertools
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml
from PIL import Image

from screen_translator.recognition.shape import BOX, LINE, ShapeReader, pack, unpack
from tests.screens import HEIGHT, SPEC, WIDTH, YELLOW, screen

READER = ShapeReader(SPEC)
SAMPLES = Path(__file__).resolve().parent.parent / "test"


def box_screen(text: str, name: str = "USAMI"):
    """왼쪽에 이름 띠가 있는 화면 (대사창형)."""
    image = screen(text)
    area = SPEC.speaker_box.area
    left, top = round(area.x * WIDTH), round(area.y * HEIGHT)
    right, bottom = round((area.x + area.width) * WIDTH), round((area.y + area.height) * HEIGHT)
    image[top:bottom, left:right] = YELLOW
    strip = np.full((right - left, bottom - top, 3), YELLOW, np.uint8)
    cv2.putText(strip, name, (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 3, (10, 10, 10), 14)
    image[top:bottom, left:right] = np.rot90(strip)
    return image


def line_screen(text: str, name: str = "???"):
    """대사 위에 이름이 있는 화면 (소설형)."""
    image = screen(text)
    left, bottom = round(SPEC.speaker_line.x * WIDTH) + 20, round(0.725 * HEIGHT)
    cv2.putText(image, name, (left, bottom), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (245, 245, 245), 6)
    return image


@pytest.mark.parametrize("make, layout", [(box_screen, BOX), (line_screen, LINE)])
def test_same_text_by_another_speaker_is_another_dialogue(make, layout):
    a, b, other = (READER.read(make("HELLO", name)) for name in ("USAMI", "USAMI", "KOMAEDA"))
    assert a.layout == layout and a.same_dialogue(b)
    assert a.same_text(other) and not a.same_dialogue(other)
    assert not a.same_dialogue(READER.read(make("HELLOW", "USAMI")))


def test_short_dialogues_are_compared_by_their_own_size():
    """글자가 적으면 전체 넓이의 기준만으로는 다른 대사가 같아 보인다 (BR-U3-11)."""
    a = READER.read(line_screen("."))
    more = replace(a, text=a.text.copy())
    ys, xs = np.nonzero(a.text)
    more.text[ys[: len(ys) // 5], xs[: len(xs) // 5]] = False
    assert np.count_nonzero(a.text != more.text) < 0.0008 * a.text.size
    assert not a.same_text(more) and a.same_text(a)


def test_first_letters_of_line_layout_are_seen():
    """소설형은 대사가 판정용 글자 영역보다 왼쪽에서 시작한다."""

    def short(letter):
        image = line_screen("")
        at = (round(0.04 * WIDTH), round(0.84 * HEIGHT))
        cv2.putText(image, letter, at, cv2.FONT_HERSHEY_SIMPLEX, 2, (245, 245, 245), 8)
        return READER.read(image)

    assert short("A").same_dialogue(short("A")) and not short("A").same_dialogue(short("E"))


def test_empty_text_layouts_and_changed_places_never_match():
    empty = READER.read(screen())
    assert not empty.same_dialogue(READER.read(screen()))
    assert not READER.read(box_screen("HELLO")).same_dialogue(READER.read(line_screen("HELLO")))
    moved = ShapeReader(replace(SPEC, speaker_line=replace(SPEC.speaker_line, width=0.4)))
    assert not READER.read(line_screen("HELLO")).same_dialogue(moved.read(line_screen("HELLO")))
    with pytest.raises(ValueError):
        ShapeReader(replace(SPEC, speaker_box=None))


def test_pack_round_trip():
    shape = READER.read(box_screen("HELLO"))
    for mask in (shape.text, shape.speaker):
        assert np.array_equal(unpack(pack(mask)), mask)
    assert len(pack(shape.text)) < 3000


# ------------------------------------------------------------ 저장된 화면


def _samples():
    for folder in ("data", "data_4k"):
        manifest = SAMPLES / folder / "manifest.yaml"
        for item in yaml.safe_load(manifest.read_text(encoding="utf-8"))["images"] if manifest.is_file() else []:
            path = SAMPLES / folder / item["file"]
            if item["screen_type"] == "dialogue" and path.is_file():
                yield path, item


def _read(sample):
    path, item = sample
    image = Image.open(path).convert("RGB")
    if image.size != (WIDTH, HEIGHT):
        image = image.resize((WIDTH, HEIGHT), Image.LANCZOS)
    image = np.asarray(image)
    noise = np.random.default_rng(1).integers(-2, 3, image.shape)
    noisy = np.clip(image + noise, 0, 255).astype(np.uint8)
    return path.name, item, READER.read(image), READER.read(noisy)


def test_real_screens():
    """같은 대사는 찾고 다른 대사는 찾지 않는다. 이미지가 없는 PC 에서는 건너뛴다."""
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(_read, _samples()))
    if not got:
        pytest.skip("저장된 화면이 없음")
    written = [(name, item, a, b) for name, item, a, b in got if a.text_pixels]
    assert len(written) >= len(got) - 1
    missed = [name for name, _, a, b in written if not a.same_dialogue(b)]
    assert len(missed) <= 1, missed  # 놓치면 한 번 더 번역할 뿐이다
    for (name, a, x, _), (other, b, y, _) in itertools.combinations(written, 2):
        if x.same_dialogue(y):
            assert a.get("source") and a.get("source") == b.get("source"), (name, other)
