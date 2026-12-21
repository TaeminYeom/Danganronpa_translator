"""측정 이미지 목록 (`test/data/manifest.yaml`).

설계 근거: BR-U0-01 ~ 04.
형식::

    confirmed_by_user: false   # 사용자가 확인한 뒤 true 로 바꿈 (BR-U0-02)
    images:
      - file: 20261221202914_1.jpg
        game: sdr2
        screen_type: dialogue
        use_in_benchmark: true
        speaker: ウサミ
        note: ""
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

BENCHMARK_GAME = "sdr2"
BENCHMARK_SCREEN_TYPE = "dialogue"


class ManifestError(ValueError):
    """목록 오류 또는 미확인. 측정을 시작하지 않는다."""


@dataclass(frozen=True)
class BenchmarkImage:
    path: Path
    game: str
    screen_type: str
    use_in_benchmark: bool
    speaker: str = ""
    note: str = ""

    @property
    def name(self) -> str:
        return self.path.name


@dataclass(frozen=True)
class Manifest:
    confirmed_by_user: bool
    images: tuple[BenchmarkImage, ...]


def load_manifest(path: Path) -> Manifest:
    path = Path(path)
    if not path.is_file():
        raise ManifestError(f"이미지 목록이 없음: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict) or not isinstance(data.get("images"), list):
        raise ManifestError("이미지 목록 형식이 맞지 않음 (images 목록 필요)")
    images = []
    for entry in data["images"]:
        if not isinstance(entry, dict) or not entry.get("file"):
            raise ManifestError(f"이미지 항목에 file 이 없음: {entry!r}")
        images.append(
            BenchmarkImage(
                path=path.parent / str(entry["file"]),
                game=str(entry.get("game", "")),
                screen_type=str(entry.get("screen_type", "")),
                use_in_benchmark=bool(entry.get("use_in_benchmark", False)),
                speaker=str(entry.get("speaker") or ""),
                note=str(entry.get("note") or ""),
            )
        )
    return Manifest(confirmed_by_user=data.get("confirmed_by_user") is True, images=tuple(images))


def select_benchmark_images(manifest: Manifest) -> list[BenchmarkImage]:
    """측정 대상: sdr2 + dialogue + use_in_benchmark (BR-U0-01). 미확인이면 거부 (BR-U0-02)."""
    if not manifest.confirmed_by_user:
        raise ManifestError(
            "이미지 목록을 아직 사용자가 확인하지 않았습니다. 확인 후 confirmed_by_user: true 로 바꿔 주세요"
        )
    selected = [
        image
        for image in manifest.images
        if image.game == BENCHMARK_GAME and image.screen_type == BENCHMARK_SCREEN_TYPE and image.use_in_benchmark
    ]
    if not selected:
        raise ManifestError("측정 대상 이미지가 없음 (sdr2 · dialogue · use_in_benchmark)")
    missing = [str(image.path) for image in selected if not image.path.is_file()]
    if missing:
        raise ManifestError(f"이미지 파일이 없음: {', '.join(missing)}")
    return selected
