"""녹화 저장 · 읽기 시험 (BR-U1-70 ~ 73, NFR-U1-24, PU1-P7)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from screen_translator.capture.source import Frame
from screen_translator.config.store import ConfigStore
from tools import record
from tools.recording import writer as writer_module
from tools.recording.reader import RecordingError, RecordingReader
from tools.recording.writer import RecordingWriter, recorded_boxes

ROOT = Path(__file__).resolve().parent.parent
SIZE = (64, 36)
BOXES = [(0, 10, 8, 30), (0, 24, 64, 36)]
rng = np.random.default_rng(1)


def picture():
    return rng.integers(0, 256, (SIZE[1], SIZE[0], 3), np.uint8)


@pytest.fixture
def make(tmp_path):
    made = []

    def factory(**options):
        writer = RecordingWriter(
            tmp_path / f"rec{len(made)}",
            boxes=BOXES,
            info={"base_size": list(SIZE), "note": "시험"},
            clock=lambda: 100.0,
            **{"free_bytes": lambda path: 10**12, **options},
        )
        made.append(writer)
        return writer

    yield factory
    for writer in made:
        writer.close()


def pngs(writer):
    return sorted(p.name for p in (writer.folder / "regions").iterdir())


def test_saved_frames_read_back_the_same(make):
    writer = make()
    images = [picture() for _ in range(3)]
    for no, image in enumerate(images, 1):
        writer.on_frame(Frame(no, image, 100 + no * 0.1))
    writer.on_hotkey(100.25)
    assert writer.close()
    reader = RecordingReader(writer.folder)
    read = list(reader.frames())
    assert [(f.no, f.captured_at) for f in read] == [(1, 0.1), (2, 0.2), (3, 0.3)]
    for frame, image in zip(read, images):
        for left, top, right, bottom in BOXES:
            assert np.array_equal(frame.image[top:bottom, left:right], image[top:bottom, left:right])
    assert not read[0].image[:10].any()  # 저장하지 않는 곳은 검은색
    assert reader.hotkeys == [0.25] and reader.dropped == [] and reader.frame_times == [0.1, 0.2, 0.3]
    assert reader.meta["finished"] and reader.meta["frames"] == 3 and reader.meta["note"] == "시험"


def test_unchanged_regions_keep_only_the_time(make):
    writer = make()
    first = picture()
    lower = first.copy()
    lower[35, 60] ^= 255  # 아래 띠만 바뀜
    for no, image in enumerate([first, first.copy(), lower], 1):
        writer.on_frame(Frame(no, image, 100 + no * 0.1))
    writer.close()
    assert pngs(writer) == ["0-0000001.png", "1-0000001.png", "1-0000003.png"]
    read = list(RecordingReader(writer.folder).frames())
    assert len(read) == 3 and np.array_equal(read[0].image, read[1].image)
    assert read[2].image[35, 60].tolist() == lower[35, 60].tolist()


def test_overview_once_per_second(make):
    writer = make()
    for no in range(25):
        writer.on_frame(Frame(no, picture(), 100 + no * 0.1))
        time.sleep(0.002)
    writer.close()
    times = [t for t, path in RecordingReader(writer.folder).overviews if path.exists()]
    assert times == [0.0, 1.0, 2.0]


def test_overflow_is_counted_with_its_time(make, monkeypatch):
    gate = threading.Event()
    writer = make(free_bytes=lambda path: gate.wait(5) and 10**12)
    for no in range(1, 31):
        writer.on_frame(Frame(no, picture(), 100 + no * 0.01))
        if no == 1:
            time.sleep(0.05)  # 첫 화면은 저장 스레드가 이미 꺼내 감
    writer.on_hotkey(100.9)  # 가득 차도 단축키는 남김
    gate.set()
    writer.close()
    reader = RecordingReader(writer.folder)
    assert writer.dropped == 9 and reader.meta["dropped_frames"] == 9
    assert reader.dropped == [round(n * 0.01, 4) for n in range(22, 31)]
    assert len(reader.frame_times) == 21 and reader.hotkeys == [0.9]


def test_low_disk_stops_only_recording(make):
    free, told = [6 * 1024**3], []
    writer = make(free_bytes=lambda path: free[0], on_stopped=told.append)
    writer.on_frame(Frame(1, picture(), 100.0))
    time.sleep(0.1)
    free[0] = 4 * 1024**3
    for no in range(2, 6):
        writer.on_frame(Frame(no, picture(), 100.0 + no))  # 예외 없이 무시
        time.sleep(0.02)
    writer.close()
    meta = RecordingReader(writer.folder).meta
    assert len(told) == 1 and "4.0GB" in told[0]
    assert meta["frames"] == 1 and meta["finished"] and "디스크" in meta["stopped_reason"]


def test_write_error_stops_only_recording(make, monkeypatch):
    told = []
    writer = make(on_stopped=told.append)
    monkeypatch.setattr(writer, "_image", lambda *a: (_ for _ in ()).throw(OSError("disk error")))
    writer.on_frame(Frame(1, picture(), 100.0))
    writer.on_frame(Frame(2, picture(), 100.1))
    assert writer.close() and len(told) == 1 and "disk error" in told[0]


def test_close_saves_what_is_left(make):
    writer = make()
    for no in range(1, 16):
        writer.on_frame(Frame(no, picture(), 100 + no * 0.1))
    assert writer.close()
    assert len(RecordingReader(writer.folder).frame_times) == 15
    writer.on_frame(Frame(99, picture(), 200.0))  # 닫은 뒤에는 받지 않음
    assert writer.frames == 15


def test_close_gives_up_after_the_time_limit(make, monkeypatch):
    writer = make()
    real = writer._save
    monkeypatch.setattr(writer, "_save", lambda frame: (time.sleep(0.1), real(frame)))
    for no in range(1, 16):
        writer.on_frame(Frame(no, picture(), 100 + no * 0.1))
    start = time.perf_counter()
    assert writer.close(0.3) and time.perf_counter() - start < 1
    reader = RecordingReader(writer.folder)
    assert reader.meta["finished"] and len(reader.dropped) > 5
    assert len(reader.frame_times) + len(reader.dropped) == 15


def test_reader_accepts_a_cut_last_line_but_not_a_broken_middle(make):
    writer = make()
    writer.on_frame(Frame(1, picture(), 100.1))
    writer.close()
    path = writer.folder / "frames.jsonl"
    good = path.read_text(encoding="utf-8")
    path.write_text(good + '{"type": "fra', encoding="utf-8")
    assert len(RecordingReader(writer.folder).frame_times) == 1
    path.write_text('{"type": "fra\n' + good, encoding="utf-8")
    with pytest.raises(RecordingError, match="1번째"):
        RecordingReader(writer.folder)


def test_boxes_cover_translation_and_detection_areas():
    _, profile = ConfigStore(ROOT / "config" / "settings.yaml", ROOT / "profiles").load("sdr2")
    # 글자 · 아이콘 · AUTO 자리는 아래 띠 안에 들어 있음
    assert recorded_boxes(profile) == [(0, 518, 205, 1238), (0, 950, 2560, 1440)]


def test_note_is_required(capsys):
    for argv in (["--profile", "sdr2"], ["--profile", "sdr2", "--note", "  "]):
        with pytest.raises(SystemExit) as stopped:
            record.main(argv)
        assert stopped.value.code == 2
    assert "--note" in capsys.readouterr().err


def test_record_tool_attaches_writer_and_reports(tmp_path, monkeypatch, capsys):
    settings, profile = ConfigStore(ROOT / "config" / "settings.yaml", ROOT / "profiles").load("sdr2")

    def fake_launch(name, *, root, observers):
        (writer,) = observers(settings, profile)
        writer.on_frame(Frame(1, np.zeros((1440, 2560, 3), np.uint8), time.perf_counter()))
        return 0

    monkeypatch.setattr(record, "launch", fake_launch)
    assert record.main(["--profile", "sdr2", "--note", "오토 모드"], root=tmp_path) == 0
    (folder,) = (tmp_path / "data" / "recordings").iterdir()
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert (meta["note"], meta["profile"], meta["frames"]) == ("오토 모드", "sdr2", 1)
    out = capsys.readouterr().out
    assert str(folder) in out and "화면 1장" in out and "저장하지 못한 화면 0장" in out
    assert writer_module.QUEUE_FRAMES == 20
