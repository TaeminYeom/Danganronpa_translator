"""C11 TranslationStore: 번역 기록 · 캐시 · 후보를 SQLite 파일 하나에 저장한다 (PU3-R1 ~ R3, P1).

번역 스레드만 쓴다. 저장이 안 돼도 예외를 밖으로 내보내지 않는다. 번역과 표시가 먼저다 (BR-U3-90).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections import deque
from contextlib import closing
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Callable, Iterable, Iterator

import numpy as np

from screen_translator.glossary.candidates import Candidate, CandidateKind
from screen_translator.glossary.glossary import Mismatch
from screen_translator.glossary.text import compact
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.recognition.shape import TEXT_MAX_DIFF, DialogueShape, pack, unpack
from screen_translator.storage.records import (
    OK,
    TRIGGER_NAMES,
    WITHIN_S,
    CacheEntry,
    LatencyStats,
    LogRecord,
    SaveRequest,
    TranslationBasis,
)

log = logging.getLogger(__name__)

FORMAT = 1  # 표의 형식 번호 (user_version). 표를 바꾸면 올리고 옮기는 방법을 더한다
MAX_PENDING = 200  # 저장하지 못해 메모리에 들고 있는 최대 수
LOCK_WAIT_S = 0.2

_BLOCKS = (8, 16)  # 글자 모양을 나눠 세는 칸 수 (세로, 가로)
_BROKEN = (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)

_SCHEMA = """
CREATE TABLE records (
    id INTEGER PRIMARY KEY, finished_at TEXT NOT NULL, profile TEXT NOT NULL, screen_type TEXT NOT NULL,
    trigger TEXT NOT NULL, status TEXT NOT NULL, speaker_source TEXT NOT NULL, speaker TEXT NOT NULL,
    source TEXT NOT NULL, translation TEXT NOT NULL, elapsed_s REAL NOT NULL, from_cache INTEGER NOT NULL,
    partial INTEGER NOT NULL, waited_recovery INTEGER NOT NULL, retry_count INTEGER NOT NULL,
    review_reasons TEXT NOT NULL, mismatches TEXT NOT NULL, model TEXT NOT NULL, external INTEGER NOT NULL
);
CREATE INDEX records_time ON records (profile, finished_at);
CREATE TABLE cache (
    id INTEGER PRIMARY KEY, saved_at TEXT NOT NULL, profile TEXT NOT NULL, layout TEXT NOT NULL,
    detection TEXT NOT NULL, text_pixels INTEGER NOT NULL, blocks BLOB NOT NULL, text BLOB NOT NULL,
    speaker BLOB NOT NULL, speaker_source TEXT NOT NULL, speaker_translation TEXT NOT NULL,
    source TEXT NOT NULL, translation TEXT NOT NULL, model TEXT NOT NULL, request_id TEXT NOT NULL,
    terms TEXT NOT NULL, speech TEXT NOT NULL
);
CREATE INDEX cache_shape ON cache (profile, layout, detection, text_pixels, blocks);
CREATE TABLE candidates (
    id INTEGER PRIMARY KEY, profile TEXT NOT NULL, key TEXT NOT NULL, source TEXT NOT NULL,
    translation TEXT NOT NULL, kind TEXT NOT NULL, first_seen TEXT NOT NULL,
    sentence_source TEXT NOT NULL, sentence_translation TEXT NOT NULL,
    UNIQUE (profile, key)
);
"""


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _blocks(text: np.ndarray) -> np.ndarray:
    """글자 모양을 칸으로 나눠 센 픽셀 수. 두 모양의 칸별 차이의 합은 실제 차이보다 클 수 없다."""
    rows = np.linspace(0, text.shape[0], _BLOCKS[0], endpoint=False).astype(int)
    columns = np.linspace(0, text.shape[1], _BLOCKS[1], endpoint=False).astype(int)
    return np.add.reduceat(np.add.reduceat(text.astype(np.int32), rows, axis=0), columns, axis=1).ravel()


class TranslationStore:
    def __init__(self, path: Path, *, now: Callable[[], datetime] = datetime.now) -> None:
        self._path = Path(path)
        self._now = now
        self._db: sqlite3.Connection | None = None
        self._stopped = False  # 다시 시도해도 소용없음: 실행 중에 깨짐, 더 새로운 형식
        self._pending: deque[SaveRequest] = deque()
        self.notices: list[str] = []  # 사용자에게 보일 안내

    # -------------------------------------------------------------- 열고 닫기

    def open(self) -> bool:
        """DB 를 연다. 깨졌으면 이름을 바꿔 남기고 새로 만든다 (BR-U3-91)."""
        if self._db is not None:
            return True
        if self._stopped:
            return False
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self._connect()
            except sqlite3.DatabaseError as exc:
                if not self._is_broken(exc):
                    raise
                self._set_aside()
                self._connect()
        except (sqlite3.Error, OSError) as exc:
            self._disconnect()
            log.error("번역 기록 DB 를 열 수 없음: %s", exc, extra={"repeat_key": "db open"})
        return self._db is not None

    def _connect(self) -> None:
        # 시작할 때는 메인 스레드가 열고, 그 뒤로는 번역 스레드만 쓴다
        db = sqlite3.connect(self._path, timeout=LOCK_WAIT_S, isolation_level=None, check_same_thread=False)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > FORMAT:
                self._stopped = True
                self._tell(f"번역 기록 {self._path.name} 은 더 새로운 버전의 프로그램이 만든 것이라 저장하지 않습니다")
                db.close()
                return
            if db.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise _broken_error()
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            if version == 0:
                db.executescript(f"BEGIN IMMEDIATE;{_SCHEMA}PRAGMA user_version={FORMAT};COMMIT;")
        except BaseException:
            db.close()
            raise
        self._db = db

    @staticmethod
    def _is_broken(exc: sqlite3.Error) -> bool:
        return (getattr(exc, "sqlite_errorcode", None) or 0) & 0xFF in _BROKEN

    def _set_aside(self) -> None:
        """깨진 파일을 지우지 않고 이름만 바꾼다. WAL 파일도 함께 옮긴다."""
        name = f"{self._path.stem}.broken-{self._now():%Y%m%d-%H%M%S}{self._path.suffix}"
        for tail in ("-wal", "-shm", ""):
            old = self._path.with_name(self._path.name + tail)
            if old.exists():
                old.rename(self._path.with_name(name + tail))
        self._tell(f"번역 기록 {self._path.name} 이 깨져 있어 {name} 으로 남겨 두고 새로 만듭니다")

    def _tell(self, notice: str) -> None:
        self.notices.append(notice)
        log.error(notice)

    def _disconnect(self) -> None:
        db, self._db = self._db, None
        if db is not None:
            db.close()

    def close(self) -> None:
        if self._pending and self._db is not None:
            self._write_pending()
        if self._pending:
            log.warning("저장하지 못한 번역 %d건을 버리고 종료", len(self._pending))
        self._disconnect()

    def _failed(self, what: str, exc: Exception) -> None:
        log.error("번역 기록 DB 오류 (%s): %s", what, exc, extra={"repeat_key": f"db {what}"})
        if isinstance(exc, sqlite3.Error) and self._is_broken(exc):
            # 실행 중에 깨진 것이 드러남: 저장 · 캐시를 멈추고 다음 시작 때 치운다 (PU3-R3)
            self._stopped = True
            self._pending.clear()
            self._disconnect()

    # ------------------------------------------------------------------ 저장

    def save(self, request: SaveRequest) -> tuple[bool, bool]:
        """(모두 저장됨, 후보가 바뀜). 실패한 것은 들고 있다가 다음 저장 때 먼저 쓴다 (PU3-R2)."""
        if self._stopped:
            return False, False
        self._pending.append(request)
        changed = self._write_pending() if self.open() else False
        lost = len(self._pending) - MAX_PENDING
        if lost > 0:
            for _ in range(lost):
                self._pending.popleft()
            log.error("저장하지 못한 번역이 많아 오래된 %d건을 버림", lost, extra={"repeat_key": "db lost"})
        return not self._pending and not self._stopped, changed

    def _write_pending(self) -> bool:
        changed = False
        while self._pending and self._db is not None:
            db = self._db
            try:
                db.execute("BEGIN IMMEDIATE")
                try:
                    changed |= self._write(db, self._pending[0])
                    db.execute("COMMIT")
                except BaseException:
                    if db.in_transaction:
                        db.execute("ROLLBACK")
                    raise
            except sqlite3.Error as exc:
                self._failed("저장", exc)
                break
            except Exception as exc:
                # 이 항목 자체의 문제. 남겨 두면 뒤의 저장까지 계속 막힌다
                log.error("저장할 수 없는 번역 1건을 버림: %s", type(exc).__name__, extra={"repeat_key": "db item"})
            self._pending.popleft()
        return changed

    def _write(self, db: sqlite3.Connection, request: SaveRequest) -> bool:
        r = request.record
        row = {
            "finished_at": r.finished_at.isoformat(timespec="milliseconds"), "profile": r.profile,
            "screen_type": r.screen_type, "trigger": r.trigger, "status": r.status,
            "speaker_source": r.speaker_source, "speaker": r.speaker, "source": r.source,
            "translation": r.translation, "elapsed_s": r.elapsed_s, "from_cache": r.from_cache,
            "partial": r.partial, "waited_recovery": r.waited_recovery, "retry_count": r.retry_count,
            "review_reasons": _json(r.review_reasons),
            "mismatches": _json([(m.source, m.expected) for m in r.mismatches]),
            "model": r.model, "external": r.external,
        }  # fmt: skip
        _insert(db, "records", row)
        if request.cache is not None:
            self._write_cache(db, r, request.cache)
        return any([self._write_candidate(db, r.profile, c) for c in request.candidates])

    def _write_cache(self, db: sqlite3.Connection, record: LogRecord, entry: CacheEntry) -> None:
        """기준 안에 든 이전 항목을 지우고 새 것 하나로 바꾼다 (BR-U3-13, 27)."""
        for number, _ in list(self._matches(db, record.profile, entry.shape)):
            db.execute("DELETE FROM cache WHERE id = ?", (number,))
        shape, result, basis = entry.shape, entry.result, entry.basis
        row = {
            "saved_at": record.finished_at.isoformat(timespec="milliseconds"), "profile": record.profile,
            "layout": shape.layout, "detection": shape.detection, "text_pixels": shape.text_pixels,
            "blocks": _blocks(shape.text).astype("<u2").tobytes(), "text": pack(shape.text),
            "speaker": pack(shape.speaker), "speaker_source": result.speaker_source,
            "speaker_translation": result.speaker_translation, "source": result.source,
            "translation": result.translation, "model": basis.model, "request_id": basis.request_id,
            "terms": _json(basis.terms), "speech": basis.speech,
        }  # fmt: skip
        _insert(db, "cache", row)

    @staticmethod
    def _write_candidate(db: sqlite3.Connection, profile: str, candidate: Candidate) -> bool:
        """처음 보는 말이거나, 비어 있던 번역을 채웠으면 True (BR-U3-50, 51)."""
        sentence = candidate.sentence or ("", "")
        done = db.execute(
            "INSERT INTO candidates (profile, key, source, translation, kind, first_seen, sentence_source,"
            " sentence_translation) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (profile, key) DO UPDATE SET translation = excluded.translation, sentence_source = '',"
            " sentence_translation = '' WHERE translation = '' AND excluded.translation != ''",
            (
                profile, compact(candidate.source), candidate.source, candidate.translation, candidate.kind.value,
                candidate.first_seen.isoformat(timespec="seconds"), *sentence,
            ),
        )  # fmt: skip
        return done.rowcount > 0

    # ------------------------------------------------------------------ 조회

    def find(self, profile: str, shape: DialogueShape) -> list[CacheEntry]:
        """같은 대사로 보이는 저장된 번역. 쓸 수 있는지는 부르는 쪽이 조건을 보고 정한다."""
        if not self.open():
            return []
        assert self._db is not None
        try:
            return [
                CacheEntry(
                    shape,
                    TranslationResult(row["speaker_source"], row["speaker_translation"], row["source"], row["translation"]),
                    TranslationBasis(
                        row["model"], row["request_id"], tuple((s, t) for s, t in json.loads(row["terms"])), row["speech"]
                    ),
                )
                for _, row in self._matches(self._db, profile, shape)
            ]
        except Exception as exc:
            self._failed("캐시 조회", exc)
            return []

    @staticmethod
    def _matches(db: sqlite3.Connection, profile: str, shape: DialogueShape) -> Iterator[tuple[int, sqlite3.Row]]:
        """글자 픽셀 수 → 칸별 픽셀 수 → 글자 모양 → 이름 모양 순으로 좁힌다 (PU3-P1).

        앞의 둘은 색인에 들어 있어, 큰 모양 값은 거의 맞는 항목에서만 읽는다.
        """
        limit = TEXT_MAX_DIFF * shape.text.size
        rows = db.execute(
            "SELECT id, blocks FROM cache WHERE profile = ? AND layout = ? AND detection = ?"
            " AND text_pixels BETWEEN ? AND ?",
            (profile, shape.layout, shape.detection, shape.text_pixels - limit, shape.text_pixels + limit),
        ).fetchall()
        if not rows:
            return
        blocks = np.frombuffer(b"".join(blob for _, blob in rows), "<u2").reshape(len(rows), -1).astype(np.int32)
        near = np.abs(blocks - _blocks(shape.text)).sum(axis=1) <= limit
        with closing(db.cursor()) as cursor:
            cursor.row_factory = sqlite3.Row
            for index in np.flatnonzero(near):
                row = cursor.execute("SELECT * FROM cache WHERE id = ?", (rows[index][0],)).fetchone()
                stored = DialogueShape(shape.layout, shape.detection, unpack(row["text"]), unpack(row["speaker"]))
                if shape.same_dialogue(stored):
                    yield row["id"], row

    def candidates(self, profile: str) -> list[Candidate]:
        """저장된 후보를 처음 나온 순서로."""
        return [
            Candidate(
                row["source"], row["translation"], CandidateKind(row["kind"]), datetime.fromisoformat(row["first_seen"]),
                (row["sentence_source"], row["sentence_translation"]) if row["sentence_source"] else None,
            )
            for row in self._rows("SELECT * FROM candidates WHERE profile = ? ORDER BY id", (profile,))
        ]  # fmt: skip

    def records(self, profile: str, since: datetime | None = None) -> Iterator[LogRecord]:
        start = since.isoformat(timespec="milliseconds") if since else ""
        query = "SELECT * FROM records WHERE profile = ? AND finished_at >= ? ORDER BY finished_at, id"
        for row in self._rows(query, (profile, start)):
            values = dict(row)
            del values["id"]
            for name in ("from_cache", "partial", "waited_recovery", "external"):
                values[name] = bool(values[name])
            values["finished_at"] = datetime.fromisoformat(values["finished_at"])
            values["review_reasons"] = tuple(json.loads(values["review_reasons"]))
            values["mismatches"] = tuple(Mismatch(s, e) for s, e in json.loads(values["mismatches"]))
            yield LogRecord(**values)

    def _rows(self, query: str, values: tuple) -> Iterable[sqlite3.Row]:
        """DB 를 읽을 수 없으면 sqlite3.Error 를 그대로 낸다."""
        if not self.open():
            raise sqlite3.OperationalError("번역 기록 DB 를 열 수 없음")
        assert self._db is not None
        with closing(self._db.cursor()) as cursor:
            cursor.row_factory = sqlite3.Row
            yield from cursor.execute(query, values)

    @classmethod
    def open_to_read(cls, path: Path) -> TranslationStore:
        """확인 도구용: 읽기만 한다. 앱이 켜져 있어도 된다. 파일이 없거나 읽을 수 없으면 sqlite3.Error."""
        store = cls(path)
        db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != FORMAT:
                raise sqlite3.OperationalError(f"읽을 수 없는 형식 번호: {version}")
        except BaseException:
            db.close()
            raise
        store._db = db
        return store


def _insert(db: sqlite3.Connection, table: str, row: dict[str, object]) -> None:
    names = ", ".join(row)
    db.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))


def _broken_error() -> sqlite3.DatabaseError:
    exc = sqlite3.DatabaseError("quick_check 에서 오류를 찾음")
    exc.sqlite_errorcode = sqlite3.SQLITE_CORRUPT
    return exc


def latency(records: Iterable[LogRecord]) -> dict[str, LatencyStats]:
    """자동 · 수동 · 수동 재번역별 응답 시간 (BR-U3-43, 108). 기록이 없는 종류는 넣지 않는다."""
    groups: dict[str, list[LogRecord]] = {}
    for record in records:
        groups.setdefault(record.trigger, []).append(record)
    found = {}
    for trigger in TRIGGER_NAMES:
        group = groups.get(trigger, [])
        done = [r for r in group if r.status == OK]
        times = [r.elapsed_s for r in done if not r.from_cache and not r.waited_recovery]
        if group:
            found[trigger] = LatencyStats(
                count=len(times),
                within=sum(t <= WITHIN_S for t in times),
                median_s=median(times) if times else 0.0,
                max_s=max(times, default=0.0),
                cached=sum(r.from_cache for r in done),
                waited=sum(r.waited_recovery and not r.from_cache for r in done),
                failed=len(group) - len(done),
            )
    return found
