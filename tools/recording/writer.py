"""RecordingWriter: 캡처한 화면을 저장 스레드에서 쓴다 (BR-U1-70 ~ 73, NFR-U1-23, 24, PU1-P7).

폴더 구성 (`data/recordings/<날짜시각>/`)::

    meta.json        프로필, 상황 메모, 영역, 끝난 뒤의 합계
    frames.jsonl     화면 · 단축키 · 빠진 화면의 시각 (한 줄에 하나)
    regions/         번역 · 감지 영역 PNG. 바뀐 화면만
    overview/        전체 화면 JPEG, 1초에 1장
"""

from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

import cv2
import numpy as np

from screen_translator.capture.source import Frame
from screen_translator.config.models import Profile
from screen_translator.handlers.image_ops import RegionSpec, StackedRegion, to_pixels

log = logging.getLogger(__name__)

QUEUE_FRAMES = 20
OVERVIEW_INTERVAL_S = 1.0
MIN_FREE_BYTES = 5 * 1024**3
JPEG_QUALITY = 80

Box = tuple[int, int, int, int]  # 왼쪽, 위, 오른쪽, 아래 (픽셀)


def recorded_boxes(profile: Profile) -> list[Box]:
    """저장할 영역: 번역 영역 + 감지 영역. 다른 영역 안에 든 것은 뺀다."""
    region, screen = profile.translate_region, profile.dialogue_screen
    specs: list[RegionSpec] = [p.region for p in region.parts] if isinstance(region, StackedRegion) else [region]
    specs += [screen.text_area, screen.progress_icon.area, screen.auto_mark.area]
    boxes = list(dict.fromkeys(to_pixels(s, profile.capture_target.base_size) for s in specs))

    def inside(a: Box, b: Box) -> bool:
        return a != b and a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]

    return [a for a in boxes if not any(inside(a, b) for b in boxes)]


class RecordingWriter:
    """`CaptureObserver` 구현. 캡처 스레드에서는 대기열에 넣기만 한다."""

    def __init__(
        self,
        folder: Path,
        *,
        boxes: Sequence[Box],
        info: dict[str, Any],
        on_stopped: Callable[[str], None] = lambda reason: None,
        free_bytes: Callable[[Path], int] = lambda path: shutil.disk_usage(path).free,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.folder = folder
        self._boxes = list(boxes)
        self._on_stopped = on_stopped
        self._free_bytes = free_bytes
        self._clock = clock
        self._t0 = clock()
        self._changed = threading.Condition()
        self._items: deque[tuple[str, Any]] = deque()
        self._waiting_frames = 0
        self._closing = False
        self._deadline = float("inf")
        self._saved: list[tuple[int, np.ndarray] | None] = [None] * len(self._boxes)
        self._next_overview = float("-inf")
        self._last_t = 0.0

        self.frames = 0
        self.dropped = 0
        self.hotkeys = 0
        self.bytes = 0
        self.stopped_reason = ""

        folder.mkdir(parents=True)
        (folder / "regions").mkdir()
        (folder / "overview").mkdir()
        self._meta = {**info, "started_at": datetime.now().isoformat(timespec="seconds"), "boxes": self._boxes}
        self._write_meta(finished=False)
        self._log = (folder / "frames.jsonl").open("w", encoding="utf-8", newline="\n")
        self._thread = threading.Thread(target=self._run, name="recording", daemon=True)
        self._thread.start()

    # -------------------------------------------------- 캡처 스레드에서 부름

    def on_frame(self, frame: Frame) -> None:
        with self._changed:
            if self._closing or self.stopped_reason:
                return
            if self._waiting_frames >= QUEUE_FRAMES:
                self.dropped += 1
                self._items.append(("dropped", frame.captured_at))
            else:
                self._waiting_frames += 1
                self._items.append(("frame", frame))
            self._changed.notify()

    def on_hotkey(self, pressed_at: float) -> None:
        with self._changed:
            if self._closing or self.stopped_reason:
                return
            self.hotkeys += 1
            self._items.append(("hotkey", pressed_at))
            self._changed.notify()

    # ------------------------------------------------------------------ 끝내기

    def close(self, timeout_s: float = 2.0) -> bool:
        """남은 화면을 timeout_s 까지 저장하고 끝낸다. 다 못 쓴 화면은 빠진 것으로 센다."""
        with self._changed:
            if not self._closing:
                self._closing = True
                self._deadline = time.perf_counter() + timeout_s
            self._changed.notify()
        self._thread.join(timeout_s + 0.5)
        return not self._thread.is_alive()

    @property
    def duration_s(self) -> float:
        return self._last_t

    # -------------------------------------------------------------- 저장 스레드

    def _run(self) -> None:
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._items or self._closing)
                if not self._items:
                    break
                kind, value = self._items.popleft()
                if kind == "frame":
                    self._waiting_frames -= 1
            if self.stopped_reason:
                continue
            try:
                if kind == "frame" and time.perf_counter() > self._deadline:
                    self.dropped += 1
                    kind, value = "dropped", value.captured_at
                if kind == "frame":
                    self._save(value)
                else:
                    self._line({"type": kind, "t": self._time(value)})
            except Exception as exc:
                log.exception("녹화 저장 중 오류")
                self._stop(f"저장하지 못함: {exc}")
        try:
            self._log.close()
            self._write_meta(finished=True)
        except (OSError, ValueError):
            log.exception("녹화를 마무리하지 못함")

    def _save(self, frame: Frame) -> None:
        t = self._time(frame.captured_at)
        if t >= self._next_overview:
            free = self._free_bytes(self.folder)
            if free < MIN_FREE_BYTES:
                self._stop(f"디스크 여유 공간 부족 ({free / 1024**3:.1f}GB)")
                return
            self._next_overview = t + OVERVIEW_INTERVAL_S
            name = f"overview/{frame.no:07d}.jpg"
            self._image(name, frame.image, ".jpg", [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            self._line({"type": "overview", "t": t, "file": name})

        for index, (left, top, right, bottom) in enumerate(self._boxes):
            part = frame.image[top:bottom, left:right]
            saved = self._saved[index]
            if saved is None or not np.array_equal(saved[1], part):
                self._image(region_file(index, frame.no), part, ".png", [cv2.IMWRITE_PNG_COMPRESSION, 1])
                self._saved[index] = (frame.no, part)
        self._line({"type": "frame", "no": frame.no, "t": t, "images": [s[0] for s in self._saved if s]})
        self.frames += 1
        self._last_t = t

    def _image(self, name: str, rgb: np.ndarray, ext: str, options: list[int]) -> None:
        ok, data = cv2.imencode(ext, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), options)
        if not ok:
            raise OSError(f"{name} 을 만들 수 없음")
        (self.folder / name).write_bytes(data)
        self.bytes += len(data)

    def _line(self, record: dict[str, Any]) -> None:
        self._log.write(json.dumps(record) + "\n")

    def _time(self, at: float) -> float:
        return round(at - self._t0, 4)

    def _stop(self, reason: str) -> None:
        """녹화만 멈춘다. 번역은 계속된다 (BR-U1-73)."""
        self.stopped_reason = reason
        log.warning("녹화를 멈춤: %s", reason)
        self._on_stopped(reason)

    def _write_meta(self, *, finished: bool) -> None:
        self._meta |= {
            "finished": finished,
            "frames": self.frames,
            "dropped_frames": self.dropped,
            "hotkeys": self.hotkeys,
            "duration_s": self.duration_s,
            "bytes": self.bytes,
            "stopped_reason": self.stopped_reason,
        }
        text = json.dumps(self._meta, ensure_ascii=False, indent=2)
        (self.folder / "meta.json").write_text(text + "\n", encoding="utf-8")


def region_file(index: int, no: int) -> str:
    return f"regions/{index}-{no:07d}.png"
