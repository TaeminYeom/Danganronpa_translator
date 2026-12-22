"""창 위치 저장 시험 (AC-05-3)."""

from __future__ import annotations

import pytest

from screen_translator.display.window_state import WindowState, WindowStateStore, place_window

MAIN = WindowState(0, 0, 2560, 1400)
TALL = WindowState(2560, -300, 1440, 2520)


def test_save_and_load(tmp_path):
    store = WindowStateStore(tmp_path / "data" / "window_state.json")
    assert store.load() is None
    store.save(WindowState(1, -2, 300, 400))
    store.save(WindowState(5, 6, 700, 800))
    assert store.load() == WindowState(5, 6, 700, 800)
    assert [p.name for p in (tmp_path / "data").iterdir()] == ["window_state.json"]


@pytest.mark.parametrize("body", ["", "{", "[]", '{"x": 1}', '{"x": 1, "y": 2, "width": 0, "height": 5}',
                                  '{"x": "1", "y": 2, "width": 3, "height": 5}'])  # fmt: skip
def test_broken_file_is_ignored(tmp_path, body):
    path = tmp_path / "w.json"
    path.write_text(body, encoding="utf-8")
    assert WindowStateStore(path).load() is None


def test_first_run_prefers_portrait_screen():
    state = place_window(None, [MAIN, TALL])
    assert (state.width, state.height) == (1296, 1008)
    assert TALL.x <= state.x and state.x + state.width <= TALL.x + TALL.width
    assert place_window(None, [MAIN]).width == 2304


def test_saved_place_is_used_only_when_reachable():
    saved = WindowState(2600, 100, 800, 600)
    assert place_window(saved, [MAIN, TALL]) == saved
    assert place_window(saved, [MAIN]) != saved  # 모니터 분리
    assert place_window(WindowState(0, -500, 800, 600), [MAIN]) != WindowState(0, -500, 800, 600)
