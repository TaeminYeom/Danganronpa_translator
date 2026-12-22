"""저장소 시험 (AC-14-1, 2, AC-15-1 ~ 4, AC-16-2, 4, BR-U3-13, 14, 27, 40 ~ 55, 90 ~ 93, PU3-R1 ~ R4, P1)."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pytest

from screen_translator.glossary.candidates import Candidate, CandidateKind
from screen_translator.glossary.glossary import Glossary, GlossaryEntry, Mismatch
from screen_translator.glossary.loader import load_glossary
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.recognition.shape import LINE, DialogueShape
from screen_translator.storage import store as store_module
from screen_translator.storage.records import (
    AUTO, IMPROVE, MANUAL, CacheEntry, LogRecord, SaveRequest, TranslationBasis, basis_of,
)  # fmt: skip
from screen_translator.storage.store import TranslationStore, latency
from screen_translator.storage.text_files import RecordKeeper, TextFiles, format_record

AT = datetime(2026, 12, 22, 12, 41, 3)
RESULT = TranslationResult("ウサミ", "우사미", "はい", "네")
BASIS = TranslationBasis("m", "r")


def shape(seed=0, *, speaker=0, layout=LINE, detection="d", pixels=4000):
    """실제 크기의 만든 글자 모양."""
    random = np.random.default_rng(seed)
    text = np.zeros((122, 1088), bool)
    text.ravel()[random.choice(text.size, pixels, replace=False)] = True
    name = np.zeros((40, 576), bool)
    name[5:20, 30 * speaker : 30 * speaker + 25] = True
    return DialogueShape(layout, detection, text, name)


def record(**changes):
    values = dict(finished_at=AT, profile="sdr2", trigger=AUTO, status="ok", elapsed_s=0.71, model="m", external=False,
                  speaker_source="ウサミ", speaker="우사미", source="はい", translation="네")  # fmt: skip
    return LogRecord(**(values | changes))


def request(cached=None, translation="네", candidates=(), basis=BASIS, **changes):
    entry = CacheEntry(cached, replace(RESULT, translation=translation), basis) if cached is not None else None
    return SaveRequest(record(translation=translation, **changes), entry, tuple(candidates))


def candidate(source="田中キングダム", translation="타나카 킹덤", kind=CandidateKind.EMPHASIS, at=AT, sentence=None):
    return Candidate(source, translation, kind, at, sentence)


def translations(store, wanted, profile="sdr2"):
    return [e.result.translation for e in store.find(profile, wanted)]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "data" / "translations.db"


@pytest.fixture
def store(path):
    made = TranslationStore(path, now=lambda: AT)
    assert made.open() and made.notices == []
    yield made
    made.close()


# ---------------------------------------------------------------- 기록


def test_record_round_trip_and_reopen(store, path):
    full = record(trigger=IMPROVE, retry_count=1, review_reasons=("이유",), mismatches=(Mismatch("超高校級", "초고교급"),),
                  waited_recovery=True, partial=True, external=True)  # fmt: skip
    failed = record(status="TIMEOUT", source="", translation="", finished_at=AT + timedelta(seconds=1))
    assert store.save(SaveRequest(full)) == (True, False)
    store.save(SaveRequest(failed))
    store.save(request(profile="other"))
    store.close()
    again = TranslationStore(path)
    assert list(again.records("sdr2")) == [full, failed]
    assert list(again.records("sdr2", AT + timedelta(milliseconds=500))) == [failed]
    again.close()


def test_latency_counts_only_plain_successes():
    records = [
        *(record(elapsed_s=s) for s in (1.0, 2.0, 3.0, 5.0)),
        record(from_cache=True, elapsed_s=0.1), record(waited_recovery=True, elapsed_s=99),
        record(status="TIMEOUT", elapsed_s=10), record(trigger=MANUAL, partial=True, elapsed_s=0.8),
    ]  # fmt: skip
    found = latency(records)
    auto = found[AUTO]
    assert (auto.count, auto.within, auto.ratio, auto.median_s, auto.max_s) == (4, 3, 0.75, 2.5, 5.0)
    assert (auto.cached, auto.waited, auto.failed) == (1, 1, 1)
    assert found[MANUAL].count == 1 and IMPROVE not in found


# ---------------------------------------------------------------- 캐시


def test_cache_finds_same_dialogue_only(store, path):
    store.save(request(shape(1)))
    assert translations(store, shape(1)) == ["네"]
    others = [shape(2), shape(1, speaker=1), shape(1, detection="e"), shape(1, layout="box"), shape(1, pixels=3000)]
    assert [translations(store, s) for s in others] == [[]] * 5
    assert translations(store, shape(1), "other") == []  # 프로필마다 따로 (BR-U3-14)
    store.close()
    again = TranslationStore(path)
    (entry,) = again.find("sdr2", shape(1))  # 다시 실행해도 남음 (AC-16-2)
    assert entry.result == RESULT and entry.basis == BASIS
    again.close()


def test_new_translation_replaces_every_match(store):
    store.save(request(shape(1), "처음"))
    db = store._db
    db.execute("INSERT INTO cache SELECT NULL, " + ", ".join(
        c[1] for c in db.execute("PRAGMA table_info(cache)").fetchall()[1:]) + " FROM cache")  # fmt: skip
    assert len(translations(store, shape(1))) == 2  # 둘 이상이면 부르는 쪽이 쓰지 않음 (BR-U3-13)
    store.save(request(shape(1), "새 번역"))
    assert translations(store, shape(1)) == ["새 번역"]


def test_small_differences_are_tolerated_up_to_the_limit(store):
    store.save(request(shape(1)))
    near, far = shape(1), shape(1)
    ys, xs = np.nonzero(near.text)
    near.text[ys[:90], xs[:90]] = False
    far.text[ys[:130], xs[:130]] = False
    assert translations(store, near) == ["네"] and translations(store, far) == []


def test_basis_follows_only_what_was_used():
    entries = [
        GlossaryEntry("term", "超高校級", "초고교급"),
        GlossaryEntry("person", "宇佐美", "우사미", speaker=("ウサミ",), speech="귀엽게"),
        GlossaryEntry("term", "修学旅行", "수학여행"),
    ]
    result = TranslationResult("ウサミ", "", "超高校級の…", "초고교급의…")

    def basis(*changed, model="m", request_id="r"):
        return basis_of(result, Glossary(changed or entries), model, request_id)

    same = basis()
    assert same.terms == (("超高校級", "초고교급"),) and same.speech == "귀엽게"
    assert basis(entries[0], entries[1], replace(entries[2], target="여행")) == same  # 나오지 않은 말
    assert basis(entries[0], replace(entries[1], target="우사미 선생", source="別名")) == same  # 화자 표기만 바뀜
    for other in (
        basis(replace(entries[0], target="초고교생"), *entries[1:]),  # 표기 변경
        basis(*entries[1:]),  # 삭제
        basis(entries[0], replace(entries[1], speech="차갑게")),
        basis(model="m2"),
        basis(request_id="r2"),
        basis_of(result, None, "m", "r"),
    ):
        assert other != same
    added = replace(result, source="超高校級の希望")
    assert basis_of(added, Glossary(entries), "m", "r") != basis_of(
        added, Glossary([*entries, GlossaryEntry("term", "希望", "희망")]), "m", "r"
    )


# ---------------------------------------------------------------- 후보


def test_candidates_are_kept_once_and_filled_later(store):
    sentence = ("これは『禁句』だ", "이건 그거야")
    assert store.save(request(candidates=[candidate("禁句", "", sentence=sentence)]))[1]
    later = AT + timedelta(hours=1)
    assert not store.save(request(candidates=[candidate("禁 句", "", at=later)]))[1]
    assert store.candidates("sdr2") == [candidate("禁句", "", sentence=sentence)]
    assert store.save(request(candidates=[candidate("禁句", "금구", at=later)]))[1]
    assert not store.save(request(candidates=[candidate("禁句", "다른 번역", at=later)]))[1]
    assert store.candidates("sdr2") == [candidate("禁句", "금구")]
    assert store.candidates("other") == []


# ---------------------------------------------------------------- 오류


def test_one_translation_is_saved_whole_or_not_at_all(store, monkeypatch):
    monkeypatch.setattr(store, "_write_candidate", lambda *a: (_ for _ in ()).throw(sqlite3.OperationalError("disk")))
    assert store.save(request(shape(1), candidates=[candidate()])) == (False, False)
    assert list(store.records("sdr2")) == [] and translations(store, shape(1)) == []
    monkeypatch.undo()
    assert store.save(request(shape(2), "둘째")) == (True, True)  # 밀린 것부터 저장
    assert [r.translation for r in store.records("sdr2")] == ["네", "둘째"]


def test_locked_database_is_retried_and_not_renamed(store, path):
    other = sqlite3.connect(path, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    start = time.perf_counter()
    assert store.save(request(shape(1)))[0] is False
    assert time.perf_counter() - start < 1
    assert store.find("sdr2", shape(1)) == []
    other.execute("ROLLBACK")
    other.close()
    assert store.save(request())[0] and len(list(store.records("sdr2"))) == 2
    assert [p.name for p in path.parent.glob("*broken*")] == []


def test_unopenable_path_translates_without_cache(tmp_path):
    (tmp_path / "data").write_text("파일")
    store = TranslationStore(tmp_path / "data" / "translations.db")
    assert not store.open() and store.find("sdr2", shape()) == [] and store.save(request())[0] is False
    (tmp_path / "data").unlink()
    assert store.save(request())[0] and len(list(store.records("sdr2"))) == 2
    store.close()


def test_pending_is_limited(tmp_path, caplog):
    (tmp_path / "data").write_text("파일")
    store = TranslationStore(tmp_path / "data" / "translations.db")
    for n in range(store_module.MAX_PENDING + 3):
        store.save(request(elapsed_s=float(n)))
    assert "버림" in caplog.text
    (tmp_path / "data").unlink()
    store.save(request(elapsed_s=999.0))
    kept = [r.elapsed_s for r in store.records("sdr2")]
    assert len(kept) == store_module.MAX_PENDING + 1 and (kept[0], kept[-1]) == (3.0, 999.0)
    store.close()


@pytest.mark.parametrize("damage", ["whole", "middle"])
def test_broken_file_is_kept_aside(path, damage):
    first = TranslationStore(path)
    for n in range(60):
        first.save(request(shape(n)))
    first.close()
    body = bytearray(path.read_bytes())
    if damage == "whole":
        body[:] = b"not a database" * 500
    else:
        body[8192:-4096] = b"\xff" * (len(body) - 12288)
    path.write_bytes(body)
    store = TranslationStore(path, now=lambda: AT)
    assert store.open() and list(store.records("sdr2")) == []
    kept = path.with_name("translations.broken-20261222-124103.db")
    assert kept.read_bytes() == bytes(body) and kept.name in store.notices[0]
    assert store.save(request())[0]
    store.close()


def test_damage_found_while_running_stops_saving(store, path, monkeypatch):
    broken = store_module._broken_error()
    monkeypatch.setattr(store, "_write", lambda *a: (_ for _ in ()).throw(broken))
    assert store.save(request())[0] is False
    monkeypatch.undo()
    assert store.save(request())[0] is False and store.find("sdr2", shape()) == []
    assert path.exists()  # 치우는 것은 다음 시작 때


def test_newer_format_is_left_alone(path):
    TranslationStore(path).open()
    db = sqlite3.connect(path)
    db.execute(f"PRAGMA user_version={store_module.FORMAT + 1}")
    db.close()
    store = TranslationStore(path)
    assert not store.open() and "더 새로운 버전" in store.notices[0]
    assert store.save(request())[0] is False and len(store.notices) == 1


def test_no_place_for_address_or_error_text():
    names = " ".join(LogRecord.__dataclass_fields__) + store_module._SCHEMA
    assert not any(word in names for word in ("url", "address", "key_", "api", "detail", "error"))


# ---------------------------------------------------------------- 속도


def test_lookup_and_save_are_fast_with_20000_dialogues(store):
    """조회 0.15초, 1건 저장 50ms (NFR-U3-02, 03). 글자 양은 실제처럼 퍼져 있다. 3번 재서 가장 빠른 값."""
    db = store._db
    db.execute("BEGIN")
    made = [CacheEntry(shape(n, pixels=1500 + 60 * (n % 100)), RESULT, BASIS) for n in range(200)]
    for entry in made:
        store._write_cache(db, record(), entry)
    columns = [c[1] for c in db.execute("PRAGMA table_info(cache)").fetchall()[1:]]
    for _ in range(99):
        db.execute(f"INSERT INTO cache SELECT NULL, {', '.join(columns)} FROM cache WHERE id <= 200")
    db.execute("DELETE FROM cache WHERE text_pixels = 1500")
    store._write_cache(db, record(), made[0])
    db.execute("COMMIT")
    assert db.execute("SELECT count(*) FROM cache").fetchone()[0] > 19_000

    def fastest(action):
        spent = []
        for _ in range(3):
            start = time.perf_counter()
            action()
            spent.append(time.perf_counter() - start)
        return min(spent)

    wanted = made[0].shape
    assert len(store.find("sdr2", wanted)) == 1
    assert fastest(lambda: store.find("sdr2", wanted)) < 0.15
    assert fastest(lambda: store.save(request(wanted, candidates=[candidate()]))) < 0.05


# ---------------------------------------------------------------- 텍스트 파일


def test_record_text():
    assert format_record(record()) == "[12:41:03] 자동 0.71초\n우사미\n  はい\n  네\n\n"
    text = format_record(record(from_cache=True, mismatches=(Mismatch("超高校級", "초고교급"),)))
    assert "자동 0.71초 (캐시)" in text and "용어집과 다름: 超高校級 = 초고교급" in text
    text = format_record(record(trigger=IMPROVE, retry_count=1, review_reasons=("오역",), translation="가\n나"))
    assert "수동 재번역 0.71초 (재번역 1회)" in text and "\n  가\n  나\n" in text and "재번역 이유: 오역" in text
    assert "번역 실패 (TIMEOUT)" in format_record(record(status="TIMEOUT", source="", translation=""))


@pytest.fixture
def keeper(store, tmp_path):
    return RecordKeeper(store, TextFiles(tmp_path / "data"))


def test_records_go_to_dated_files_and_can_be_rebuilt(keeper, tmp_path):
    folder = tmp_path / "data" / "records" / "sdr2"
    for at in (AT, AT + timedelta(minutes=1), AT + timedelta(days=1)):
        assert keeper.save(request(finished_at=at), None)
    before = {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir()}
    assert set(before) == {"2026-12-22.txt", "2026-12-23.txt"} and before["2026-12-22.txt"].count("우사미") == 2
    (folder / "2026-12-22.txt").write_text("DB 에 없는 기록", encoding="utf-8")
    (folder / "2026-12-23.txt").unlink()
    assert TextFiles(tmp_path / "data").rebuild(keeper.store.records("sdr2")) == 2
    after = {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir()}
    assert after.pop("2026-12-22.txt.bak1") == "DB 에 없는 기록" and after == before


def test_candidate_file_is_a_valid_glossary(keeper, tmp_path):
    path = tmp_path / "data" / "candidates" / "sdr2.yaml"
    speaker = candidate("ソニア", "소니아", CandidateKind.SPEAKER)
    assert keeper.save(request(candidates=[candidate(), speaker]), None)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("#") and "여기서 고치지 말고" in text and "田中キングダム" in text
    entries = load_glossary(path).entries()
    assert [(e.category, e.source, e.target) for e in entries] == [
        ("term", "田中キングダム", "타나카 킹덤"), ("person", "ソニア", "소니아"),
    ]  # fmt: skip
    assert "2026-12-22 12:41" in entries[0].note
    # 용어집에 옮긴 말은 빠지고, 번역을 못 찾은 후보는 대사를 함께 적음 (BR-U3-52, 54)
    glossary = Glossary([GlossaryEntry("term", "田中キングダム", "타나카 킹덤")])
    keeper.save(request(candidates=[candidate("禁句", "", sentence=("『禁句』だ", "그거야"))]), glossary)
    text = path.read_text(encoding="utf-8")
    assert "田中キングダム" not in text and "『禁句』だ -> 그거야" in text and "target: ''" in text


def test_no_candidate_file_without_candidates(keeper, tmp_path):
    assert keeper.refresh_candidates("sdr2", None) and not (tmp_path / "data" / "candidates").exists()


def test_text_failure_still_saves_to_database(keeper, tmp_path):
    (tmp_path / "data" / "records").write_text("막음")
    assert keeper.save(request(), None) is False
    assert len(list(keeper.store.records("sdr2"))) == 1


def test_read_only_view_works_while_the_app_is_open(store, path):
    store.save(request())
    viewer = TranslationStore.open_to_read(path)
    assert len(list(viewer.records("sdr2"))) == 1
    with pytest.raises(sqlite3.Error):
        viewer._db.execute("DELETE FROM records")
    viewer.close()
    with pytest.raises(sqlite3.Error):
        TranslationStore.open_to_read(path.with_name("none.db"))
    assert not path.with_name("none.db").exists()
