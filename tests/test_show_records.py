"""기록 확인 도구 시험 (AC-15-2, BR-U3-43, 44, NFR-U3-07)."""

from __future__ import annotations

import os
from datetime import datetime

import pytest
import yaml

from screen_translator.glossary.candidates import Candidate, CandidateKind
from screen_translator.single_instance import SingleInstance
from screen_translator.storage.records import AUTO, IMPROVE, MANUAL, OK, LogRecord, SaveRequest
from screen_translator.storage.store import TranslationStore
from tests.test_config_store import profile_data
from tools.show_records import DONE, EMPTY, FAILED, main

NAME = f"Local\\screen_translator_test_records_{os.getpid()}"


def record(trigger, elapsed, day=22, status=OK, **values):
    return LogRecord(datetime(2026, 12, day, 9, 0), "game", trigger, status, elapsed, "m", False, source="はい",
                     translation="네", **values)  # fmt: skip


@pytest.fixture
def show(tmp_path, capsys):
    folder = tmp_path / "profiles" / "game"
    folder.mkdir(parents=True)
    (folder / "profile.yaml").write_text(yaml.safe_dump(profile_data(glossary_path="glossary.yaml")), encoding="utf-8")
    (folder / "glossary.yaml").write_text(
        "entries:\n  - {category: term, source: 希望, target: 희망, evidence: [], note: 시험}\n", encoding="utf-8"
    )

    def run(*argv, records=()):
        if records:
            store = TranslationStore(tmp_path / "data" / "translations.db")
            for item in records:
                store.save(SaveRequest(item))
            store.close()
        code = main(["--profile", "game", *argv], root=tmp_path, make_instance=lambda: SingleInstance(NAME))
        out, err = capsys.readouterr()
        return code, out, err

    return run


def test_ratio_leaves_out_what_is_not_comparable(show):
    code, out, _ = show(
        records=[
            record(AUTO, 1.0), record(AUTO, 3.0), record(AUTO, 3.01), record(AUTO, 2.0),
            record(AUTO, 0.1, from_cache=True), record(AUTO, 60.0, waited_recovery=True), record(AUTO, 9.0, status="TIMEOUT"),
            record(MANUAL, 1.5, partial=True), record(IMPROVE, 1.0, status="FORMAT"),
        ]
    )  # fmt: skip
    assert code == DONE
    lines = out.splitlines()
    assert lines.pop(0) == "[대사]"
    assert lines[0] == (
        "자동: 3초 이내 75.0% (3/4), 중앙값 2.50초, 최대 3.01초  (뺀 것: 저장된 번역 1, 서버를 기다림 1, 실패 1)"
    )
    assert lines[1] == "수동: 3초 이내 100.0% (1/1), 중앙값 1.50초, 최대 1.50초"
    assert lines[2] == "수동 재번역: 잴 수 있는 번역 없음  (뺀 것: 실패 1)"


def test_menus_are_counted_apart_from_dialogues(show):
    """3초 목표는 대사에만 적용한다 (BR-U4-43)."""
    _, out, _ = show(records=[record(AUTO, 1.0), record(AUTO, 4.0, screen_type="menu"), record(MANUAL, 2.0, screen_type="item")])
    lines = out.splitlines()
    assert lines[0] == "[대사]" and "100.0% (1/1)" in lines[1]
    assert lines[2] == "[메뉴 · 아이템 · 증거품]" and "0.0% (0/1)" in lines[3] and lines[4].startswith("수동: ")


def test_since(show):
    code, out, _ = show("--since", "2026-12-22", records=[record(AUTO, 9.0, day=21), record(AUTO, 1.0)])
    assert code == DONE and "(1/1)" in out
    assert show("--since", "2026-12-23")[0] == EMPTY


def test_nothing_recorded(show, tmp_path):
    code, out, _ = show()
    assert code == EMPTY and "아직 없습니다" in out and not (tmp_path / "data").exists()  # 읽기만 함
    assert show(records=[record(AUTO, 1.0)])[0] == DONE
    assert main(["--profile", "other"], root=tmp_path) == EMPTY


def test_broken_file_is_not_touched(show, tmp_path):
    path = tmp_path / "data" / "translations.db"
    path.parent.mkdir()
    path.write_bytes(b"not a database" * 100)
    code, _, err = show()
    assert code == FAILED and "읽거나 쓸 수 없습니다" in err and path.read_bytes().startswith(b"not a")


def test_rebuild_text(show, tmp_path):
    code, out, _ = show("--rebuild-text", records=[record(AUTO, 1.0, day=21), record(AUTO, 1.0)])
    files = sorted((tmp_path / "data" / "records" / "game").iterdir())
    assert code == DONE and [f.name for f in files] == ["2026-12-21.txt", "2026-12-22.txt"] and "2개" in out
    assert "  はい\n  네" in files[0].read_text(encoding="utf-8")


def test_rebuild_writes_candidates_that_are_not_in_the_glossary(show, tmp_path):
    seen = datetime(2026, 12, 22)
    found = tuple(Candidate(s, t, CandidateKind.EMPHASIS, seen) for s, t in (("禁句", "금구"), ("希望", "희망")))
    store = TranslationStore(tmp_path / "data" / "translations.db")
    store.save(SaveRequest(record(AUTO, 1.0), candidates=found))
    store.close()
    code, out, _ = show("--rebuild-text")
    text = (tmp_path / "data" / "candidates" / "game.yaml").read_text(encoding="utf-8")
    assert code == DONE and "후보 1개" in out and "禁句" in text and "希望" not in text


def test_rebuild_is_refused_while_the_app_is_running(show, tmp_path):
    app = SingleInstance(NAME)
    assert app.acquire()
    try:
        code, _, err = show("--rebuild-text", records=[record(AUTO, 1.0)])
        assert code == FAILED and "켜져 있습니다" in err and not (tmp_path / "data" / "records").exists()
        assert show()[0] == DONE  # 보기만 하는 것은 된다
    finally:
        app.release()


def test_works_while_the_app_has_the_file_open(show, tmp_path):
    store = TranslationStore(tmp_path / "data" / "translations.db")
    store.save(SaveRequest(record(AUTO, 1.0)))
    try:
        assert show()[0] == DONE
    finally:
        store.close()
