"""로그 시험 (BR-U1-46, PU1-R5, R6, SE2, SE3)."""

from __future__ import annotations

import logging

import pytest

from screen_translator import logs
from screen_translator.logs import RepeatFilter, close_logging, setup_logging
from tests.fakes import FakeClock

log = logging.getLogger("screen_translator.test")


@pytest.fixture(autouse=True)
def clean():
    yield
    close_logging()


def test_secret_is_masked_everywhere(tmp_path):
    setup_logging(tmp_path, secrets=["sk-very-secret", "", "local-no-key"])
    log.warning("응답 %r", "key=sk-very-secret")
    try:
        raise RuntimeError("sk-very-secret in error")
    except RuntimeError:
        log.exception("오류")
    text = (tmp_path / "app.log").read_text(encoding="utf-8")
    assert "sk-very-secret" not in text and text.count("****") >= 2 and "RuntimeError" in text


def test_files_rotate_and_only_five_remain(tmp_path, monkeypatch):
    monkeypatch.setattr(logs, "MAX_BYTES", 500)
    setup_logging(tmp_path)
    for n in range(100):
        log.warning("줄 %03d %s", n, "x" * 50)
    files = sorted(p.name for p in tmp_path.iterdir())
    assert files == ["app.log", "app.log.1", "app.log.2", "app.log.3", "app.log.4"]
    assert "줄 099" in (tmp_path / "app.log").read_text(encoding="utf-8")


def test_repeated_errors_are_counted_not_written():
    clock = FakeClock()
    repeat = RepeatFilter(clock)

    def record(key="a"):
        made = logging.LogRecord("n", logging.WARNING, "", 0, "실패 %s", ("x",), None)
        if key:
            made.repeat_key = key
        return made

    assert repeat.filter(record())
    for _ in range(5):
        clock.advance(10)
        assert not repeat.filter(record())
    assert repeat.filter(record("b")) and repeat.filter(record(None)) and repeat.filter(record(None))
    clock.advance(11)
    later = record()
    assert repeat.filter(later) and later.getMessage() == "실패 x (그사이 같은 오류 5번 더)"


def test_unwritable_folder_tells_once_and_continues(tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("")
    setup_logging(blocker / "logs")
    log.warning("계속 동작")
    assert capsys.readouterr().err.count("번역은 계속됩니다") == 1


def test_write_failure_tells_once(tmp_path, capsys):
    setup_logging(tmp_path)
    handler = logging.getLogger(logs.LOGGER_NAME).handlers[0]
    handler.stream.close()
    for _ in range(3):
        log.warning("x")
    assert capsys.readouterr().err.count("번역은 계속됩니다") == 1


def test_key_added_while_running_is_masked(tmp_path):
    setup_logging(tmp_path, secrets=["sk-fake-old"])
    logs.add_secret("sk-fake-new")
    log.warning("sk-fake-old sk-fake-new")
    close_logging()
    text = (tmp_path / "app.log").read_text(encoding="utf-8")
    assert "sk-fake" not in text and "****" in text
