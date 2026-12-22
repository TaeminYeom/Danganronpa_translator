"""시작 · 종료 시험 (AC-01-1, AC-01-3, BR-U1-07, 08, 49, PU1-R7). 창은 화면에 띄우지 않는다."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from screen_translator import app as app_module  # noqa: E402
from screen_translator.app import EXIT_ALREADY_RUNNING, EXIT_CONFIG, EXIT_OK, launch, run_steps  # noqa: E402
from screen_translator.single_instance import SingleInstance  # noqa: E402
from tests.fakes import StallingServer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HOTKEYS = (  # 실제로 등록되므로 아무도 쓰지 않을 키로 한다
    "hotkeys:\n  translate_now: Ctrl+Alt+Shift+F22\n  improve: Ctrl+Alt+Shift+F21\n"
    "  toggle_auto: Ctrl+Alt+Shift+F20\n  toggle_source: Ctrl+Alt+Shift+F19\n"
)
TEST_INSTANCE = "Local\\screen_translator_test_app"


@pytest.fixture
def root(tmp_path, monkeypatch):
    """프로필만 복사한 빈 작업 폴더. 게임이 켜져 있어도 잡지 않게 프로그램 이름을 바꾼다."""
    monkeypatch.setattr(app_module, "SingleInstance", lambda: SingleInstance(TEST_INSTANCE))
    (tmp_path / "config").mkdir()
    folder = tmp_path / "profiles" / "sdr2"
    folder.mkdir(parents=True)
    shutil.copy(ROOT / "profiles" / "sdr2" / "profile.yaml", folder)
    path = folder / "profile.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("DR2_us.exe", "no_such_game.exe"), encoding="utf-8")
    return tmp_path


def settings(root: Path, body: str) -> None:
    (root / "config" / "settings.yaml").write_text(body, encoding="utf-8")


def test_missing_profile_lists_available(root, capsys):
    assert launch(None, root=root) == EXIT_CONFIG
    assert launch("typo", root=root) == EXIT_CONFIG
    err = capsys.readouterr().err
    assert err.count("sdr2") == 2 and "typo" in err


def test_config_errors_name_file_and_item(root, capsys):
    settings(root, "server:\n  timeout_s: -1\n")
    assert launch("sdr2", root=root) == EXIT_CONFIG
    err = capsys.readouterr().err
    assert "settings.yaml" in err and "server.timeout_s" in err


def test_remote_server_without_key_names_the_variable(root, capsys, monkeypatch):
    monkeypatch.delenv("SOME_TEST_KEY", raising=False)
    settings(root, "server:\n  base_url: https://example.invalid/v1\n  api_key_env: SOME_TEST_KEY\n")
    assert launch("sdr2", root=root) == EXIT_CONFIG
    assert "SOME_TEST_KEY" in capsys.readouterr().err


def test_second_run_is_refused(root, capsys):
    other = SingleInstance(TEST_INSTANCE)
    assert other.acquire()
    try:
        assert launch("sdr2", root=root) == EXIT_ALREADY_RUNNING
    finally:
        other.release()
    assert "이미 실행 중" in capsys.readouterr().err


def test_runs_without_game_and_closes_fast_while_model_is_loading(root, capsys):
    """게임 없음 + 모델 준비 요청이 끝나지 않는 상태에서 창을 닫으면 3초 안에 종료 (NFR-U1-13)."""
    qt = QApplication.instance() or QApplication([])
    seen: dict = {}
    with StallingServer("silent") as server:
        settings(root, f"server:\n  base_url: {server.base_url}\n{HOTKEYS}")

        def close() -> None:
            window = next(w for w in qt.topLevelWidgets() if w.objectName() == "translation-window" and w.isVisible())
            seen["status"] = window.status.text()
            seen["requested"] = server.received.is_set()
            seen["closed_at"] = time.perf_counter()
            window.close()

        QTimer.singleShot(1500, close)
        assert launch("sdr2", root=root) == EXIT_OK
        assert time.perf_counter() - seen["closed_at"] < 3
    out = capsys.readouterr().out
    assert "번역 창을 엽니다" in out and "F22" in out and "app.log" in out
    assert seen["status"] == "게임 창을 찾는 중" and seen["requested"]
    assert set(json.loads((root / "data" / "window_state.json").read_text())) == {"x", "y", "width", "height"}
    text = (root / "data" / "logs" / "app.log").read_text(encoding="utf-8")
    assert "시작" in text and "종료" in text and "ERROR" not in text


def test_shutdown_continues_after_a_failing_step(caplog):
    done = []

    def broken():
        raise RuntimeError("boom")

    run_steps([("a", lambda: done.append("a")), ("b", broken), ("c", lambda: done.append("c"))])
    assert done == ["a", "c"] and "종료 단계 실패: b" in caplog.text
