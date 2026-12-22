"""화면 확인 도구와 실제 프로필의 화면 정의 시험 (NFR-U4-10 ~ 12, 23)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from PIL import Image

from screen_translator.translation.model_client import ModelUnavailable
from tests.fakes import ok_response
from tests.panels import panel_screen
from tests.screens import PROFILE, screen
from tests.test_shape import box_screen
from tools import check_screens as tool

ROOT = Path(__file__).resolve().parent.parent


class FakeModel:
    def __init__(self, dialogue="dialogue", translation="이름", error=None):
        self.dialogue, self.translation, self.error, self.calls = dialogue, translation, error, 0

    def chat(self, messages, options, *, timeout_s=None):
        self.calls += 1
        if self.error:
            raise self.error
        kind = "menu" if self.calls <= 3 else self.dialogue  # 준비 1번, 등록한 화면 1번, 모르는 화면 1번 뒤에 대사
        body = {"screen_type": kind, "source": "名前", "translation": self.translation}
        return ok_response(json.dumps(body, ensure_ascii=False))


@pytest.fixture
def root(tmp_path):
    """합성 화면 3장: 등록한 메뉴, 소설형 대사, 대사창형 대사."""
    folder = tmp_path / "profiles" / "sdr2"
    folder.mkdir(parents=True)
    data = yaml.safe_load((ROOT / "profiles" / "sdr2" / "profile.yaml").read_text(encoding="utf-8"))
    side = {"x": 0.6, "y": 0.02, "width": 0.3, "height": 0.05, "color": [40, 160, 60]}
    data["panels"] = [
        {"name": "시험 메뉴", "type": "menu", "marks": [side], "region": {"x": 0, "y": 0, "width": 1, "height": 1},
         "text_area": {"x": 0.05, "y": 0.15, "width": 0.9, "height": 0.55}}
    ]  # fmt: skip
    data["glossary_path"] = None
    (folder / "profile.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    images = tmp_path / "test" / "data"
    images.mkdir(parents=True)
    for name, image in (("m", panel_screen("ITEM")), ("d", screen("HELLO")), ("b", box_screen("HELLO"))):
        Image.fromarray(image).save(images / f"{name}.png", compress_level=1)
    write_list(tmp_path, "시험 메뉴")
    return tmp_path


def write_list(root, name, dialogue_name=None):
    entries = [
        {"file": "m.png", "screen_type": "menu", "screen": name},
        {"file": "d.png", "screen_type": "dialogue", "screen": dialogue_name},
        {"file": "b.png", "screen_type": "dialogue"},
        {"file": "gone.png", "screen_type": "menu"},
    ]
    (root / "test" / "data" / "manifest.yaml").write_text(yaml.safe_dump({"images": entries}, allow_unicode=True), encoding="utf-8")


def run(root, *argv, model=None):
    return tool.main(["--profile", "sdr2", *argv], root=root, make_client=lambda endpoint: model)


def test_kinds_are_checked_against_the_list(root, capsys):
    assert run(root) == tool.OK
    out = capsys.readouterr().out
    assert "✅ m.png: 시험 메뉴" in out and "화면 3장 (등록한 화면 1장) 가운데 0장" in out and "1장은 건너뜁니다" in out
    write_list(root, "")
    assert run(root) == tool.PROBLEM and "정답 '등록 안 함', 판정 '시험 메뉴'" in capsys.readouterr().out
    write_list(root, "시험 메뉴", "시험 메뉴")
    assert run(root) == tool.PROBLEM and "❌ d.png" in capsys.readouterr().out
    write_list(root, "없는 화면")
    assert run(root) == tool.PROBLEM and "프로필에 없음" in capsys.readouterr().err


def test_translation_asks_the_kind_only_where_the_app_does(root, capsys):
    model = FakeModel()
    assert run(root, "--translate", model=model) == tool.OK
    out = capsys.readouterr().out
    assert model.calls == 4 and "b.png" not in out and "✅ 합격: 번역 3번" in out


@pytest.mark.parametrize("values, message", [({"dialogue": "menu"}, "종류를 menu"), ({"translation": "名前"}, "일본어가 남음")])
def test_wrong_kind_or_text_fails(root, capsys, values, message):
    assert run(root, "--translate", model=FakeModel(**values)) == tool.PROBLEM
    assert message in capsys.readouterr().out


def test_server_error_and_no_screens(root, capsys):
    assert run(root, "--translate", model=FakeModel(error=ModelUnavailable("down"))) == tool.NOT_CHECKED
    shutil.rmtree(root / "test")
    assert run(root) == tool.NOT_CHECKED and "저장된 화면이 없어" in capsys.readouterr().err


def test_color_of_a_place(root, capsys):
    assert run(root, "--color", "test/data/m.png", "0.6", "0.02", "0.3", "0.05") == tool.OK
    out = capsys.readouterr().out
    assert "color: [40, 160, 60]" in out and "특징으로 쓸 수 있음" in out
    assert run(root, "--color", "test/data/m.png", "0.5", "0.0", "0.3", "0.05") == tool.PROBLEM
    assert run(root, "--color", "test/data/m.png", "0.9", "0", "0.3", "0.1") == tool.NOT_CHECKED
    assert run(root, "--color", "none.png", "0", "0", "1", "1") == tool.NOT_CHECKED


def test_shipped_definitions_find_the_saved_screens(capsys):
    """실제 화면이 있는 PC 에서만. 등록한 화면은 모두 알아보고 대사 화면은 0장 (NFR-U4-10)."""
    screens, _ = tool.load_screens(ROOT)
    if not screens:
        pytest.skip("저장된 화면이 없음")
    assert tool.main(["--profile", "sdr2"]) == tool.OK, capsys.readouterr().out


def test_shipped_definitions_ignore_drawn_dialogues():
    from screen_translator.recognition.panels import PanelReader

    reader = PanelReader(PROFILE.panels)
    assert [spec.name for spec in PROFILE.panels] == ["도움말", "통신부", "메인 메뉴"]
    assert all(reader.find(image) is None for image in (screen("HELLO", icon=True), box_screen("HELLO")))
