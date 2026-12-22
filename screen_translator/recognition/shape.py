"""DialogueShape: 화면에서 뽑은 대사의 생김새와 같은 대사인지의 판정 (BR-U3-10 ~ 12, 28, PU3-C1).

같은 글자라도 말한 인물이 다르면 다른 대사다. 화자 이름은 두 형태의 자리에서 읽는다.

- 대사창형 (box): 왼쪽 이름 띠의 어두운 글자
- 소설형 (line): 대사 위 이름 줄의 밝은 글자

기준은 엄격하게 둔다. 놓치면 한 번 더 번역할 뿐이지만, 잘못 맞으면 틀린 번역이 나온다.
"""

from __future__ import annotations

import hashlib
import zlib
from dataclasses import dataclass, replace

import numpy as np

from screen_translator.config.models import DialogueScreenSpec
from screen_translator.recognition.evidence import TEXT_DARK, ScreenEvidenceReader, halved, text_mask

BOX, LINE = "box", "line"

TEXT_MAX_DIFF = 0.0008  # 글자 영역 전체에 대한 비율
TEXT_MAX_INK_DIFF = 0.05  # 그 대사의 글자 픽셀에 대한 비율
BOX_MAX_DIFF = 0.01  # 이름 띠 전체에 대한 비율
LINE_MAX_INK_DIFF = 0.10  # 이름 글자 픽셀에 대한 비율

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
