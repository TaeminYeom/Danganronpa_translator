"""가짜 캡처와 가짜 모델 서버로 앱 전체를 돌리는 시험 (AC-06-3, 4, AC-12-1, AC-13-2, AC-16-1, 2, PU3-R7, SE1, SE2).

번역 → 저장 → 끔 → 다시 실행 → 저장된 번역을 표시. 게임 · 실제 모델 · 화면은 쓰지 않는다.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from screen_translator import app as app_module  # noqa: E402
from screen_translator.app import EXIT_OK, App, launch  # noqa: E402
from screen_translator.single_instance import SingleInstance  # noqa: E402
from tests.fakes import FakeCapturer, StallingServer  # noqa: E402
from tests.panels import panel_screen  # noqa: E402
from tests.screens import SPEC, YELLOW, _fill  # noqa: E402
from tests.test_app import HOTKEYS, TEST_INSTANCE  # noqa: E402
from tests.test_shape import line_screen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KEY = "sk-fake-full-flow"
LIMIT_S = 10.0


def reply(translation: str, source: str = "超高校級だ") -> str:
    body = {"speaker_source": "ウサミ", "speaker_translation": "우사미", "source": source, "translation": translation}
    return json.dumps(body, ensure_ascii=False)


def complete(text: str):
    """다 나타난 대사 화면 (진행 아이콘이 있음)."""
    image = line_screen(text)
    _fill(image, SPEC.progress_icon.area, YELLOW)
    return image


class Play:
    """앱 1번 실행. 단계 (할 일, 끝났는지) 를 차례로 하고 창을 닫는다. 앱이 도는 동안 화면을 계속 보낸다."""

    def __init__(self, root: Path, monkeypatch, image) -> None:
        self.root, self.image = root, image
        self.app: App | None = None
        self.stuck = ""
        self.close_s = 99.0
        play = self

        class SpyApp(App):
            def __init__(self, *args, **values):
                super().__init__(*args, **values)
                play.app = self

        def capturer(frames, **values):
            play.frames = frames
            return FakeCapturer()

        monkeypatch.setattr(app_module, "App", SpyApp)
        monkeypatch.setattr(app_module, "WindowCapturer", capturer)

    @property
    def shown(self) -> list[str]:
        return [line.translation for line in self.app.window._board.lines]

    @property
    def status(self) -> str:
        return self.app.window.status.text()

    def run(self, *steps) -> None:
        qt = QApplication.instance() or QApplication([])
        waiting, started = list(steps), [None]
        closed_at = [0.0]

        def step() -> bool:
            """True = 시간을 넘겨 그만둠."""
            action, done = waiting[0]
            if started[0] is None:
                started[0] = time.perf_counter()
                action()
            if done():
                waiting.pop(0)
                started[0] = None
                return False
            if time.perf_counter() - started[0] < LIMIT_S:
                return False
            self.stuck = f"남은 단계 {len(waiting)}개, 상태 {self.status!r}, 번역 {self.shown}"
            return True

        def tick():
            if self.app is None or not self.app.window.isVisible():
                return
            self.frames.publish(self.image, time.perf_counter())
            if waiting:
                try:
                    if not step():
                        return
                except Exception as exc:  # Qt 는 예외를 삼키므로 여기서 멈추고 알린다
                    self.stuck = f"남은 단계 {len(waiting)}개: {exc!r}"
            closed_at[0] = time.perf_counter()
            self.app.window.close()

        timer = QTimer()
        timer.timeout.connect(tick)
        timer.start(50)
        try:
            assert launch("sdr2", root=self.root) == EXIT_OK
        finally:
            timer.stop()
        self.close_s = time.perf_counter() - closed_at[0]
        assert not self.stuck, self.stuck
        assert self.close_s < 3


def nothing():
    pass


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "SingleInstance", lambda: SingleInstance(TEST_INSTANCE))
    monkeypatch.setenv("FULL_FLOW_KEY", KEY)
    (tmp_path / "config").mkdir()
    folder = tmp_path / "profiles" / "sdr2"
    folder.mkdir(parents=True)
    text = (ROOT / "profiles" / "sdr2" / "profile.yaml").read_text(encoding="utf-8")
    assert "kind: window " in text
    (folder / "profile.yaml").write_text(
        text.replace("kind: window ", "monitor: 1\n  kind: monitor ").replace("process_name:", "# process_name:"),
        encoding="utf-8",
    )
    (folder / "glossary.yaml").write_text(
        "entries:\n  - {category: term, source: 超高校級, target: 초고교급, evidence: [], note: 시험}\n", encoding="utf-8"
    )
    return tmp_path


def write_settings(root: Path, base_url: str, extra: str = "auto:\n  enabled: true\n") -> None:
    server = f"server:\n  base_url: {base_url}\n  api_key_env: FULL_FLOW_KEY\n"
    (root / "config" / "settings.yaml").write_text(server + HOTKEYS + extra, encoding="utf-8")


def rows(root: Path, query: str) -> list[tuple]:
    with closing(sqlite3.connect(root / "data" / "translations.db")) as db:
        return db.execute(query).fetchall()


def assert_key_is_nowhere(root: Path) -> None:
    files = [p for p in (root / "data").rglob("*") if p.is_file()]
    assert {"translations.db", "app.log"} <= {p.name for p in files}
    for path in files:
        assert KEY.encode() not in path.read_bytes(), path


def test_translate_save_restart_and_show_from_the_cache(root, monkeypatch):
    with StallingServer(reply("준비"), reply("초고교급이다")) as server:
        write_settings(root, server.base_url)
        first = Play(root, monkeypatch, complete("HELLO"))
        first.run((nothing, lambda: first.shown == ["초고교급이다"]))
        assert server._script == []
    assert rows(root, "SELECT trigger, from_cache FROM records") == [("auto", 0)]
    [text] = (root / "data" / "records" / "sdr2").glob("*.txt")
    assert "우사미\n  超高校級だ\n  초고교급이다" in text.read_text(encoding="utf-8")

    # 다시 실행: 준비 요청 1번, F9 1번, 형식이 틀린 응답 2번만 쓴다. 저장된 번역에는 요청이 없다
    with StallingServer(reply("준비"), reply("초고교급이야"), f"키는 {KEY}", f"키는 {KEY}") as server:
        write_settings(root, server.base_url)
        second = Play(root, monkeypatch, complete("HELLO"))
        left = []

        def press(image=None):
            second.image = second.image if image is None else image
            second.app._stage.request_manual(time.perf_counter())

        def from_cache():
            left.append(len(server._script))
            return second.shown == ["초고교급이다"]

        second.run(
            (nothing, from_cache),
            (press, lambda: second.shown == ["초고교급이야"]),
            (lambda: second.app._control.on_action("toggle_auto", 0.0), lambda: not second.app._stage._auto),
            (lambda: press(complete("BYEBYE")), lambda: "번역 실패" in second.status),
        )
        assert left[-1] == 3 and server._script == []
    kinds = rows(root, "SELECT trigger, from_cache, status FROM records ORDER BY id")
    assert kinds[:3] == [("auto", 0, "ok"), ("auto", 1, "ok"), ("manual", 0, "ok")] and kinds[3][2] == "FORMAT"
    assert rows(root, "SELECT translation FROM cache") == [("초고교급이야",)]
    assert "키는 ****" in (root / "data" / "logs" / "app.log").read_text(encoding="utf-8")
    assert_key_is_nowhere(root)


def test_settings_change_and_hotkeys_while_running(root, monkeypatch):
    monkeypatch.setenv("NEW_FLOW_KEY", KEY + "-new")
    with StallingServer(reply("준비"), reply("초고교급이다")) as server:
        write_settings(root, server.base_url, extra="")
        play = Play(root, monkeypatch, complete("HELLO"))
        path = root / "config" / "settings.yaml"
        original = path.read_text(encoding="utf-8")
        window = lambda: play.app.window  # noqa: E731
        spent = {}

        def save(name, text):
            def action():
                spent[name] = time.perf_counter()
                path.write_text(text, encoding="utf-8")

            return action

        def seen(name, done):
            def check():
                if done():
                    spent[name] = time.perf_counter() - spent[name]
                    return True
                return False

            return check

        def label(name):
            return window().findChild(QLabel, name)

        external = "server:\n  base_url: https://example.invalid/v1\n  api_key_env: NEW_FLOW_KEY\n" + HOTKEYS
        play.run(
            (nothing, lambda: "준비됨" in play.status and label("auto-text").text() == "자동 번역 꺼짐"),
            (lambda: play.app._control.on_action("toggle_source", 0.0), lambda: window()._board.options.show_source),
            (lambda: play.app._control.on_action("toggle_auto", 0.0), lambda: play.shown == ["초고교급이다"]),
            # 단축키로 바꾼 상태는 다른 항목을 바꿔도 그대로다 (BR-U3-76)
            (save("글자", original + "display:\n  font_size: 21\n"),
             seen("글자", lambda: window()._board.options.font_size == 21)),
            (nothing, lambda: window()._board.options.show_source and label("auto-text").text() == "자동 번역 켜짐"),
            (save("오류", original + "display:\n  lines: 0\n"), seen("오류", lambda: "설정 오류" in play.status)),
            (save("외부", external), seen("외부", lambda: label("external-server-text").isVisible())),
            (nothing, lambda: play.app._worker._setup.config.api_key == KEY + "-new"),
        )  # fmt: skip
        assert max(spent.values()) < 2, spent
        assert "설정 오류" not in play.status
    log = (root / "data" / "logs" / "app.log").read_text(encoding="utf-8")
    assert "외부 서버 (https://example.invalid/v1)" in log
    assert_key_is_nowhere(root)


PANELS = """
panels:
  - name: 시험 메뉴
    type: menu
    marks: [{x: 0.6, y: 0.02, width: 0.3, height: 0.05, color: [40, 160, 60]}]
    region: {x: 0, y: 0, width: 1, height: 1}
    text_area: {x: 0.05, y: 0.15, width: 0.9, height: 0.55}
"""


def test_dialogue_menu_selection_and_back(root, monkeypatch):
    """대사 → 메뉴 → 선택 이동 → 처음 항목 → 대사. 실행 중에 등록한 화면도 바로 번역한다 (AC-19-1, 2, BR-U4-06, 40, 42)."""
    path = root / "profiles" / "sdr2" / "profile.yaml"
    before = path.read_text(encoding="utf-8").split("\npanels:")[0] + "\n"
    path.write_text(before, encoding="utf-8")
    replies = [reply("준비"), reply("초고교급이다"), reply("초고교급 1"), reply("초고교급 7"), reply("초고교급 끝")]
    with StallingServer(*replies) as server:
        write_settings(root, server.base_url)
        play = Play(root, monkeypatch, complete("HELLO"))

        def turn(image):
            return lambda: setattr(play, "image", image)

        first, second = panel_screen("ITEM 1"), panel_screen("ITEM 7")
        play.run(
            (nothing, lambda: play.shown == ["초고교급이다"]),
            (lambda: (turn(first)(), path.write_text(before + PANELS, encoding="utf-8")),
             lambda: play.shown == ["초고교급이다", "초고교급 1"]),
            (turn(second), lambda: play.shown == ["초고교급이다", "초고교급 7"]),
            (turn(first), lambda: play.shown == ["초고교급이다", "초고교급 1"]),
            (turn(complete("BYEBYE")), lambda: play.shown == ["초고교급이다", "초고교급 1", "초고교급 끝"]),
        )  # fmt: skip
        assert play.app.window.dialogues.items[1].speaker.isHidden() and server._script == []
    kinds = rows(root, "SELECT screen_type, from_cache FROM records ORDER BY id")
    assert kinds == [("dialogue", 0), ("menu", 0), ("menu", 0), ("menu", 1), ("dialogue", 0)]
