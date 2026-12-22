"""설정 즉시 적용 시험 (AC-02-4, AC-06-4, AC-11-3, BR-U3-34, 70 ~ 85, PU3-R5, T1). check() 를 한 번씩 부른다."""

from __future__ import annotations

import os
import time

import pytest
import yaml

from screen_translator.config.reload import MISSING_CHECKS, ConfigReloader, changed_items
from screen_translator.config.runtime import RuntimeConfig
from screen_translator.config.secrets import SecretResolver
from screen_translator.config.store import ConfigStore
from screen_translator.glossary.loader import open_glossary
from tests.test_config_store import profile_data

ENTRY = "  - {{category: term, source: {}, target: {}, evidence: [], note: 시험}}\n"
WORDS = "entries:\n" + ENTRY.format("超高校級", "초고교급")


class Rig:
    def __init__(self, root, settings="display:\n  lines: 5\n", glossary: str | None = WORDS):
        self.settings = root / "settings.yaml"
        self.folder = root / "profiles" / "game"
        self.folder.mkdir(parents=True)
        self.profile, self.glossary = self.folder / "profile.yaml", self.folder / "glossary.yaml"
        self.settings.write_text(settings, encoding="utf-8")
        self.write_profile()
        if glossary is not None:
            self.glossary.write_text(glossary, encoding="utf-8")
        store = ConfigStore(self.settings, root / "profiles")
        loaded, profile = store.load("game")
        config = RuntimeConfig("game", loaded, profile, open_glossary(self.folder, profile.glossary_path)[0], "")
        self.applied, self.reports = [], []
        self.reloader = ConfigReloader(
            config, store, SecretResolver(root / "none.yaml", {"FAKE_KEY": "sk-fake-1"}),
            apply=lambda old, new: self.applied.append((old, new)), report=self.reports.append,
        )  # fmt: skip

    def write_profile(self, **changes):
        data = profile_data(**({"glossary_path": "glossary.yaml"} | changes))
        self.write(self.profile, yaml.safe_dump(data, allow_unicode=True))

    def write(self, path, text):
        """고친 시각이 반드시 달라지게 쓴다."""
        before = path.stat().st_mtime_ns if path.exists() else 0
        path.write_text(text, encoding="utf-8")
        if path.stat().st_mtime_ns <= before:
            os.utime(path, ns=(before + 1_000_000, before + 1_000_000))

    def check(self, times=2):
        """2번이면 바뀐 것을 발견하고, 저장이 끝난 것을 확인해 적용한다."""
        for _ in range(times):
            self.reloader.check()

    @property
    def current(self) -> RuntimeConfig:
        return self.applied[-1][1]

    def items(self):
        return [i.item for i in self.reports[-1]]


@pytest.fixture
def rig(tmp_path):
    return lambda **values: Rig(tmp_path, **values)


def test_nothing_changes_nothing_happens(rig):
    r = rig()
    r.check(5)
    assert r.applied == [] and r.reports == []


def test_saved_settings_are_applied_after_the_file_settles(rig):
    r = rig()
    r.write(r.settings, "display:\n  lines: 3\ncontext:\n  lines: 7\n")
    r.check(1)
    assert r.applied == []  # 쓰는 도중일 수 있어 한 번 더 봄
    r.check(1)
    old, new = r.applied[0]
    assert (old.settings.display.lines, new.settings.display.lines, new.settings.context.lines) == (5, 3, 7)
    assert changed_items(old.settings, new.settings) == ["display.lines", "context.lines"]
    r.check(5)
    assert len(r.applied) == 1 and new.glossary is old.glossary


def test_saving_repeatedly_uses_the_last_content(rig):
    r = rig()
    for lines in (1, 2, 3, 4):
        r.write(r.settings, f"display:\n  lines: {lines}\n")
        r.check(1)
    r.check(1)
    assert [new.settings.display.lines for _, new in r.applied] == [4]


def test_one_bad_value_rejects_the_whole_file_until_fixed(rig):
    r = rig()
    r.write(r.settings, "display:\n  lines: 0\n  font_size: 40\n")
    r.check()
    assert r.applied == [] and r.items() == ["display.lines"]
    r.write(r.glossary, WORDS + ENTRY.format("希望", "희망"))  # 다른 파일은 적용됨
    r.check()
    assert len(r.current.glossary) == 2 and r.current.settings.display.font_size == 32
    r.write(r.settings, "display:\n  lines: 4\n  font_size: 40\n")
    r.check()
    assert r.reports[-1] == [] and r.current.settings.display.font_size == 40 and len(r.current.glossary) == 2


def test_restoring_the_old_content_clears_the_error(rig):
    r = rig()
    r.write(r.settings, "display: [\n")
    r.check()
    r.write(r.settings, "display:\n  lines: 5\n")
    r.check()
    assert r.reports[-1] == [] and r.applied == []


def test_bad_glossary_keeps_the_old_one(rig):
    r = rig()
    r.write(r.glossary, WORDS + ENTRY.format("超高校級", "다른 표기"))
    r.check()
    assert r.applied == [] and "표기가 서로 다름" in str(r.reports[-1][0])


def test_too_long_glossary_is_refused(rig):
    r = rig()
    r.write(r.glossary, WORDS + "".join(ENTRY.format(f"言葉{n}" * 3, f"낱말{n}" * 3) for n in range(500)))
    r.check()
    assert r.applied == [] and "너무 깁니다" in str(r.reports[-1][0])


def test_missing_file_is_reported_only_if_it_stays_missing(rig):
    r = rig()
    body = r.settings.read_text(encoding="utf-8")
    r.settings.unlink()
    r.check(2)
    r.settings.write_text(body, encoding="utf-8")
    r.check(4)
    assert r.reports == [] and r.applied == []
    r.settings.unlink()
    r.check(MISSING_CHECKS + 1)
    assert "파일이 없음" in str(r.reports[-1][0]) and r.applied == []
    r.write(r.settings, "display:\n  lines: 2\n")
    r.check()
    assert r.reports[-1] == [] and r.current.settings.display.lines == 2


def test_profile_can_point_to_another_glossary_only_if_it_is_readable(rig):
    r = rig()
    r.write_profile(glossary_path="other.yaml", scale=0.7)
    r.check()
    assert r.applied == [] and "용어집 파일이 없음" in str(r.reports[-1][0])
    other = r.folder / "other.yaml"
    r.write(other, "entries: 1\n")
    r.check()
    assert r.applied == [] and "목록이어야 함" in str(r.reports[-1][0])
    r.write(other, "entries:\n" + ENTRY.format("希望", "희망"))
    r.check()
    assert r.current.profile.scale == 0.7 and r.current.glossary.contains("希望") and r.reports[-1] == []
    r.write(other, "entries:\n" + ENTRY.format("絶望", "절망"))  # 이제 새 파일을 지켜봄
    r.check()
    assert r.current.glossary.contains("絶望")


def test_external_server_needs_a_key(rig):
    r = rig()
    server = "server:\n  base_url: https://example.invalid/v1\n  api_key_env: {}\n"
    r.write(r.settings, server.format("OTHER_KEY"))
    r.check()
    assert r.applied == [] and r.items() == ["server.api_key_env"]
    r.write(r.settings, server.format("FAKE_KEY"))
    r.check()
    assert r.current.api_key == "sk-fake-1" and not r.current.local


def test_glossary_created_while_running(rig):
    r = rig(glossary=None)
    r.check(5)
    assert r.reports == []
    r.write(r.glossary, WORDS)
    r.check()
    assert len(r.current.glossary) == 1


def test_applied_within_two_seconds(rig):
    import threading

    r, stop = rig(), threading.Event()
    thread = threading.Thread(target=r.reloader.run, args=(stop,), daemon=True)
    thread.start()
    time.sleep(0.2)
    r.write(r.settings, "display:\n  lines: 3\n")
    start = time.perf_counter()
    while not r.applied and time.perf_counter() - start < 3:
        time.sleep(0.02)
    spent = time.perf_counter() - start
    stop.set()
    thread.join(2)
    assert r.applied and spent < 1.4  # 번역 스레드가 받는 0.5초를 더해 2초 안 (NFR-U3-06)
