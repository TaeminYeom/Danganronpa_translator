"""RecordingReader: 녹화를 저장된 시각 그대로 `Frame` 으로 돌려준다 (PU1-T3).

저장한 영역 밖은 검은색이다. 시각은 녹화 시작부터의 초.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import cv2
import numpy as np

from screen_translator.capture.source import Frame
from tools.recording.writer import region_file


class RecordingError(Exception):
    """녹화 폴더를 읽을 수 없음."""


class RecordingReader:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        try:
            self.meta: dict[str, Any] = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
            lines = (folder / "frames.jsonl").read_text(encoding="utf-8").split("\n")
        except (OSError, ValueError) as exc:
            raise RecordingError(f"{folder}: 녹화를 읽을 수 없음 ({exc})") from exc
        self._records: list[dict[str, Any]] = []
        for number, line in enumerate(lines, 1):
            if not line:
                continue
            try:
                self._records.append(json.loads(line))
            except ValueError as exc:
                if number == len(lines):  # 비정상 종료로 쓰다 만 마지막 줄
                    break
                raise RecordingError(f"{folder}: frames.jsonl {number}번째 줄이 깨짐") from exc

    def _times(self, kind: str) -> list[float]:
        return [r["t"] for r in self._records if r["type"] == kind]

    @property
    def frame_times(self) -> list[float]:
        return self._times("frame")

    @property
    def dropped(self) -> list[float]:
        return self._times("dropped")

    @property
    def hotkeys(self) -> list[float]:
        return self._times("hotkey")

    @property
    def overviews(self) -> list[tuple[float, Path]]:
        return [(r["t"], self.folder / r["file"]) for r in self._records if r["type"] == "overview"]

    def frames(self) -> Iterator[Frame]:
        width, height = self.meta["base_size"]
        image = np.zeros((height, width, 3), np.uint8)
        shown: list[int | None] = [None] * len(self.meta["boxes"])
        for record in self._records:
            if record["type"] != "frame":
                continue
            if record["images"] != shown:
                image = image.copy()  # 앞에서 돌려준 화면은 바꾸지 않는다
                for index, (no, box) in enumerate(zip(record["images"], self.meta["boxes"])):
                    if no != shown[index]:
                        left, top, right, bottom = box
                        image[top:bottom, left:right] = self._region(index, no)
                shown = record["images"]
            yield Frame(record["no"], image, record["t"])

    def _region(self, index: int, no: int) -> np.ndarray:
        path = self.folder / region_file(index, no)
        try:
            data = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        except (OSError, cv2.error) as exc:
            raise RecordingError(f"{path}: 이미지를 읽을 수 없음 ({exc})") from exc
        if data is None:
            raise RecordingError(f"{path}: 이미지를 읽을 수 없음")
        return cv2.cvtColor(data, cv2.COLOR_BGR2RGB)
