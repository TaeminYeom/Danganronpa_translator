"""DialogueShape: 화면에서 뽑은 대사의 생김새와 같은 대사인지의 판정 (BR-U3-10 ~ 12, 28, PU3-C1).

같은 글자라도 말한 인물이 다르면 다른 대사다. 화자 이름은 두 형태의 자리에서 읽는다.

- 대사창형 (box): 왼쪽 이름 띠의 어두운 글자
- 소설형 (line): 대사 위 이름 줄의 밝은 글자

- 정보 화면 (panel, U4): 이름이 없고 글자 영역이 넓다. 칸마다 비교해 글자 하나가 바뀐 것도 찾는다 (BR-U4-50)

기준은 엄격하게 둔다. 놓치면 한 번 더 번역할 뿐이지만, 잘못 맞으면 틀린 번역이 나온다.
"""

from __future__ import annotations

import hashlib
import zlib
from dataclasses import dataclass, replace

import numpy as np

from screen_translator.config.models import DialogueScreenSpec
from screen_translator.handlers.image_ops import RegionSpec
from screen_translator.recognition.evidence import TEXT_DARK, ScreenEvidenceReader, halved, text_mask

BOX, LINE = "box", "line"
PANEL = "panel:"  # 정보 화면의 layout 앞부분. 뒤에 화면 이름이 붙는다

TEXT_MAX_DIFF = 0.0008  # 글자 영역 전체에 대한 비율
TEXT_MAX_INK_DIFF = 0.05  # 그 대사의 글자 픽셀에 대한 비율
BOX_MAX_DIFF = 0.01  # 이름 띠 전체에 대한 비율
LINE_MAX_INK_DIFF = 0.10  # 이름 글자 픽셀에 대한 비율
TILE = 32  # 정보 화면을 나누는 칸의 크기 (절반으로 줄인 화면의 픽셀)
TILE_MAX_DIFF = 6  # 칸 하나에서 다를 수 있는 픽셀 수

_VERSION = 1  # 모양을 뽑는 방법을 바꾸면 올린다. 이전에 저장한 것과 비교하지 않게 된다


@dataclass(frozen=True, eq=False)
class DialogueShape:
    layout: str
    detection: str  # 모양을 뽑은 자리 · 화면 크기 · 방법. 다르면 비교하지 않는다
    text: np.ndarray
    speaker: np.ndarray

    @property
    def text_pixels(self) -> int:
        return int(np.count_nonzero(self.text))

    def same_text(self, other: DialogueShape) -> bool:
        if (self.layout, self.detection) != (other.layout, other.detection):
            return False
        different = np.count_nonzero(self.text != other.text)
        ink = min(self.text_pixels, other.text_pixels)
        if self.layout.startswith(PANEL):
            return ink > 0 and (different <= TILE_MAX_DIFF or _most_in_tile(self.text != other.text) <= TILE_MAX_DIFF)
        return different <= TEXT_MAX_DIFF * self.text.size and different <= TEXT_MAX_INK_DIFF * ink and ink > 0

    def same_speaker(self, other: DialogueShape) -> bool:
        if (self.layout, self.detection) != (other.layout, other.detection):
            return False
        different = np.count_nonzero(self.speaker != other.speaker)
        if self.layout == BOX:
            return different <= BOX_MAX_DIFF * self.speaker.size
        ink = min(np.count_nonzero(self.speaker), np.count_nonzero(other.speaker))
        return different <= LINE_MAX_INK_DIFF * ink  # 둘 다 이름이 없으면 (0) 같다

    def same_dialogue(self, other: DialogueShape) -> bool:
        return self.same_text(other) and self.same_speaker(other)


def _most_in_tile(different: np.ndarray) -> int:
    """칸으로 나눴을 때 한 칸에 가장 많이 든 True 의 수."""
    height, width = different.shape
    counts = np.add.reduceat(different.astype(np.int32), np.arange(0, height, TILE), axis=0)
    return int(np.add.reduceat(counts, np.arange(0, width, TILE), axis=1).max())


def panel_shape(image: np.ndarray, layout: str, text_area: RegionSpec) -> DialogueShape:
    """정보 화면의 글자 모양. layout 은 `panel:<화면 이름>`."""
    parts = (_VERSION, image.shape[:2], text_area)
    detection = hashlib.sha256(repr(parts).encode()).hexdigest()[:16]
    return DialogueShape(layout, detection, text_mask(image, text_area), np.zeros((1, 1), bool))


class ShapeReader:
    def __init__(self, spec: DialogueScreenSpec) -> None:
        if spec.speaker_box is None or spec.speaker_line is None:
            raise ValueError("speaker_box 와 speaker_line 이 필요함")
        self._box, self._line, self._text = spec.speaker_box, spec.speaker_line, spec.text_area
        # 소설형의 대사는 이름과 같은 왼쪽 끝에서 시작한다. 판정용 글자 영역은 더 오른쪽에서 시작해 첫 글자가
        # 빠지므로, 짧은 대사를 구분할 수 있게 왼쪽을 이름 줄까지 넓힌다
        left = min(self._line.x, self._text.x)
        self._wide_text = replace(self._text, x=left, width=self._text.x + self._text.width - left)

    def _detection(self, image: np.ndarray) -> str:
        parts = (_VERSION, image.shape[:2], self._text, self._box, self._line)
        return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]

    def read(self, image: np.ndarray) -> DialogueShape:
        """image: 기준 크기의 RGB 배열."""
        detection = self._detection(image)
        if ScreenEvidenceReader.vivid_ratio(image, self._box.area) >= self._box.min_vivid_ratio:
            speaker = halved(image, self._box.area) <= TEXT_DARK
            return DialogueShape(BOX, detection, text_mask(image, self._text), speaker)
        return DialogueShape(LINE, detection, text_mask(image, self._wide_text), text_mask(image, self._line))


def pack(mask: np.ndarray) -> bytes:
    """흑백 모양을 작게 압축한다 (대사 하나에 약 2KB)."""
    head = np.array(mask.shape, "<u2").tobytes()
    return head + zlib.compress(np.packbits(mask).tobytes())


def unpack(blob: bytes) -> np.ndarray:
    height, width = (int(n) for n in np.frombuffer(blob[:4], "<u2"))
    bits = np.frombuffer(zlib.decompress(blob[4:]), np.uint8)
    return np.unpackbits(bits, count=height * width).reshape(height, width).astype(bool)
