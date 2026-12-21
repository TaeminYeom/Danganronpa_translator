"""ImageOps 시험 (BR-U0-05 · 06 · 08)."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from screen_translator.handlers.image_ops import (
    FULL_REGION,
    RegionError,
    RegionPart,
    RegionSpec,
    StackedRegion,
    crop,
    encode_png,
    prepare,
    scale,
    to_pixels,
)


def make_image(w: int = 2560, h: int = 1440) -> Image.Image:
    image = Image.new("RGB", (w, h), (0, 0, 0))
    image.putpixel((0, 0), (255, 0, 0))
    return image


def test_ratio_to_pixels_rounds():
    region = RegionSpec("box", 0.1, 0.7, 0.8, 0.3)
    assert to_pixels(region, (2560, 1440)) == (256, 1008, 2304, 1440)


def test_full_region_is_whole_image():
    assert to_pixels(FULL_REGION, (2560, 1440)) == (0, 0, 2560, 1440)


@pytest.mark.parametrize(
    "region",
    [
        RegionSpec("neg", -0.1, 0, 0.5, 0.5),
        RegionSpec("zero", 0, 0, 0, 0.5),
        RegionSpec("wide", 0.6, 0, 0.5, 0.5),
        RegionSpec("tall", 0, 0.6, 0.5, 0.5),
    ],
)
def test_invalid_regions_are_rejected(region):
    with pytest.raises(RegionError):
        to_pixels(region, (100, 100))


def test_crop_size():
    out = crop(make_image(), RegionSpec("box", 0.0, 0.5, 0.5, 0.5))
    assert out.size == (1280, 720)


def test_scale_one_returns_same_image_and_half_halves():
    image = make_image()
    assert scale(image, 1.0) is image
    assert scale(image, 0.5).size == (1280, 720)


@pytest.mark.parametrize("ratio", [0, -0.5, 1.5])
def test_invalid_scale_rejected(ratio):
    with pytest.raises(RegionError):
        scale(make_image(10, 10), ratio)


def test_png_round_trip_keeps_pixels():
    image = make_image(8, 4)
    data = encode_png(image, level=1)
    assert data.startswith(b"\x89PNG")
    back = Image.open(io.BytesIO(data))
    assert back.size == (8, 4)
    assert back.convert("RGB").getpixel((0, 0)) == (255, 0, 0)


def test_prepare_crops_scales_and_encodes():
    prepared = prepare(make_image(), RegionSpec("box", 0.0, 0.5, 1.0, 0.5), 0.5)
    assert (prepared.width, prepared.height) == (1280, 360)
    assert Image.open(io.BytesIO(prepared.png)).size == (1280, 360)


# --- 이어 붙인 영역 (StackedRegion) ---------------------------------------------

def test_stacked_region_rotates_strip_clockwise_and_stacks_left_aligned():
    image = Image.new("RGB", (100, 100), (0, 0, 0))
    # 왼쪽 띠 (x 0 ~ 10, y 20 ~ 60) 의 맨 아래 픽셀만 빨강: 시계 방향 90° 회전 뒤에는 왼쪽 위로 감
    image.putpixel((0, 59), (255, 0, 0))
    image.putpixel((99, 99), (0, 255, 0))  # 아래 띠의 오른쪽 아래
    region = StackedRegion(
        "stack",
        (
            RegionPart(RegionSpec("strip", 0.0, 0.2, 0.1, 0.4), rotate=90),
            RegionPart(RegionSpec("band", 0.0, 0.7, 1.0, 0.3)),
        ),
    )
    out = crop(image, region)
    assert out.size == (100, 10 + 30)  # 너비 = 가장 넓은 조각, 높이 = 조각 높이 합
    assert out.getpixel((0, 0)) == (255, 0, 0)
    assert out.getpixel((99, 39)) == (0, 255, 0)
    assert out.getpixel((99, 0)) == (0, 0, 0)  # 회전한 띠 (너비 40) 오른쪽 빈 곳은 검은색


def test_stacked_region_prepare_scales_whole_result():
    region = StackedRegion("s", (RegionPart(RegionSpec("a", 0, 0, 0.1, 0.5), 90), RegionPart(RegionSpec("b", 0, 0.5, 1, 0.5))))
    prepared = prepare(make_image(), region, 0.5)
    # 회전한 띠 720x256 + 아래 띠 2560x720 → 2560x976 → 절반
    assert (prepared.width, prepared.height) == (1280, 488)


@pytest.mark.parametrize(
    "region",
    [
        StackedRegion("empty", ()),
        StackedRegion("rot", (RegionPart(RegionSpec("a", 0, 0, 1, 1), rotate=45),)),
        StackedRegion("out", (RegionPart(RegionSpec("a", 0.5, 0, 0.6, 1)),)),
    ],
)
def test_invalid_stacked_region_rejected(region):
    with pytest.raises(RegionError):
        crop(make_image(10, 10), region)
