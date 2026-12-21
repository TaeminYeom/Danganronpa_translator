"""영역 자르기 · 축소 · PNG 변환 (ImageOps).

설계 근거: BR-U0-05 · 06 · 08, PT-P2 · P3, NFR-U0-07.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image


class RegionError(ValueError):
    """영역 · 축소 설정이 규칙에 맞지 않음."""


@dataclass(frozen=True)
class RegionSpec:
    """이미지 크기에 대한 비율 좌표 영역 (각 0 ~ 1). BR-U0-05."""

    name: str
    x: float
    y: float
    width: float
    height: float

    def validate(self) -> None:
        """BR-U0-06: 0 ≤ x, y / 0 < width, height / x + width ≤ 1 / y + height ≤ 1."""
        eps = 1e-9
        if self.x < 0 or self.y < 0:
            raise RegionError(f"영역 {self.name}: x, y 는 0 이상이어야 함")
        if self.width <= 0 or self.height <= 0:
            raise RegionError(f"영역 {self.name}: width, height 는 0 보다 커야 함")
        if self.x + self.width > 1 + eps or self.y + self.height > 1 + eps:
            raise RegionError(f"영역 {self.name}: 이미지 밖으로 나감 (x + width, y + height ≤ 1)")


FULL_REGION = RegionSpec("full", 0.0, 0.0, 1.0, 1.0)

ROTATIONS = (0, 90, 180, 270)


@dataclass(frozen=True)
class RegionPart:
    """이어 붙이는 영역의 한 조각. rotate = 시계 방향 회전 각도 (0 · 90 · 180 · 270)."""

    region: RegionSpec
    rotate: int = 0


@dataclass(frozen=True)
class StackedRegion:
    """여러 영역을 잘라 (필요하면 회전해) 위에서 아래로 왼쪽 정렬해 이어 붙인 영역. 빈 곳은 검은색.

    예: 대사창형의 왼쪽 이름 띠 (글자가 반시계 90° 눕혀 있음) 를 시계 방향 90° 돌려 위에,
    화면 아래 띠를 그 밑에 붙여 캐릭터 그림을 빼고 이름을 가로 글씨로 보냄 (Step 14 비교 측정 근거).
    """

    name: str
    parts: tuple[RegionPart, ...]

    def validate(self) -> None:
        if not self.parts:
            raise RegionError(f"영역 {self.name}: 조각이 1개 이상이어야 함")
        for part in self.parts:
            if part.rotate not in ROTATIONS:
                raise RegionError(f"영역 {self.name}: 회전은 {ROTATIONS} 중 하나: {part.rotate}")
            part.region.validate()


Region = RegionSpec | StackedRegion


@dataclass(frozen=True)
class PreparedImage:
    """모델에 보낼 준비가 된 이미지."""

    png: bytes
    width: int
    height: int


def to_pixels(region: RegionSpec, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """비율 영역 → 픽셀 상자 (left, top, right, bottom). 픽셀 = 크기 × 비율 (반올림)."""
    region.validate()
    w, h = size
    left = round(region.x * w)
    top = round(region.y * h)
    right = min(w, round((region.x + region.width) * w))
    bottom = min(h, round((region.y + region.height) * h))
    if right <= left or bottom <= top:
        raise RegionError(f"영역 {region.name}: {w}x{h} 이미지에서 크기가 0")
    return left, top, right, bottom


def crop(image: Image.Image, region: Region) -> Image.Image:
    if isinstance(region, RegionSpec):
        return image.crop(to_pixels(region, image.size))
    region.validate()
    pieces = []
    for part in region.parts:
        piece = image.crop(to_pixels(part.region, image.size))
        if part.rotate:
            piece = piece.rotate(-part.rotate, expand=True)  # PIL 은 반시계가 양수
        pieces.append(piece)
    out = Image.new(image.mode, (max(p.width for p in pieces), sum(p.height for p in pieces)))
    top = 0
    for piece in pieces:
        out.paste(piece, (0, top))
        top += piece.height
    return out


def validate_scale(ratio: float) -> None:
    if not 0 < ratio <= 1:
        raise RegionError(f"축소 비율은 0 보다 크고 1 이하여야 함: {ratio}")


def scale(image: Image.Image, ratio: float) -> Image.Image:
    """원본 대비 비율로 축소. 1.0 은 그대로, 그 밖은 LANCZOS (PT-P2)."""
    validate_scale(ratio)
    if ratio == 1.0:
        return image
    w, h = image.size
    new_size = (max(1, round(w * ratio)), max(1, round(h * ratio)))
    return image.resize(new_size, Image.LANCZOS)


def encode_png(image: Image.Image, level: int = 1) -> bytes:
    """PNG 변환 (PT-P3: 기본 압축 수준 1)."""
    if not 0 <= level <= 9:
        raise RegionError(f"PNG 압축 수준은 0 ~ 9: {level}")
    if image.mode not in ("RGB", "RGBA", "L"):
        image = image.convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=level)
    return buffer.getvalue()


def prepare(image: Image.Image, region: Region, ratio: float, png_level: int = 1) -> PreparedImage:
    """자르기 → 축소 → PNG."""
    out = scale(crop(image, region), ratio)
    return PreparedImage(png=encode_png(out, png_level), width=out.width, height=out.height)
