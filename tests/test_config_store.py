"""ConfigStore 시험 (AC-01-1 ~ 3, AC-02-1 ~ 3, BR-U1-01 ~ 06)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from screen_translator.config.models import Settings, parse_hotkey
from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound
from screen_translator.handlers.image_ops import RegionSpec, StackedRegion

ROOT = Path(__file__).resolve().parent.parent
AREA = {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.4}


def profile_data(**changes):
    data = {
        "capture_target": {"kind": "window", "process_name": "game.exe"},
        "translate_region": dict(AREA),
        "instruction": "Translate.",
        "dialogue_screen": {
            "text_area": dict(AREA),
            "progress_icon": {"area": dict(AREA), "min_vivid_ratio": 0.3},
            "auto_mark": {"area": dict(AREA), "min_vivid_ratio": 0.4},
        },
    }
    data.update(changes)
    return {k: v for k, v in data.items() if v is not ...}


@pytest.fixture
def make(tmp_path):
    def build(settings: str | None = "", profile: dict | str | None = None, name: str = "game") -> ConfigStore:
        if settings is not None:
            (tmp_path / "settings.yaml").write_text(settings, encoding="utf-8")
        folder = tmp_path / "profiles" / name
        folder.mkdir(parents=True, exist_ok=True)
        body = profile if isinstance(profile, str) else yaml.safe_dump(profile or profile_data(), allow_unicode=True)
        (folder / "profile.yaml").write_text(body, encoding="utf-8")
        return ConfigStore(tmp_path / "settings.yaml", tmp_path / "profiles")

    return build


def items(error: ConfigError) -> list[str]:
    return [i.item for i in error.issues]


def test_missing_settings_file_uses_defaults_and_tells(make):
    store = make(settings=None)
    settings, _ = store.load("game")
    assert settings == Settings()
    assert (settings.server.timeout_s, settings.display.lines, settings.review.enabled) == (10, 5, False)
    assert len(store.notices) == 1 and "기본값" in store.notices[0]


def test_missing_items_use_defaults_and_given_items_apply(make):
    store = make(settings="server:\n  model: other\ndisplay:\n  lines: 3\nauto:\n")
    settings, profile = store.load("game")
    assert settings.server.model == "other" and settings.server.timeout_s == 10
    assert settings.display.lines == 3 and settings.display.font_size == 32
    assert profile.name == "game" and profile.scale == 1.0
    assert store.current() == (settings, profile)


def test_profile_missing_lists_available(make):
    store = make()
    for name in (None, "nope", "../game"):
        with pytest.raises(ProfileNotFound, match="game"):
            store.load(name)


def test_all_issues_are_collected_with_file_and_item(make):
    store = make(
        settings="server:\n  timeout_s: 0\n  modle: x\ndisplay:\n  lines: 0\n  show_source: 1\nhotkeys:\n"
        "  translate_now: Foo+F9\nunknown: 1\n",
        profile=profile_data(instruction=..., scale=2),
    )
    with pytest.raises(ConfigError) as caught:
        store.load("game")
    found = items(caught.value)
    assert set(found) == {
        "server.timeout_s", "server.modle", "display.lines", "display.show_source",
        "hotkeys.translate_now", "unknown", "instruction", "scale",
    }  # fmt: skip
    assert "settings.yaml: server.timeout_s" in str(caught.value) and "profile.yaml: scale" in str(caught.value)


@pytest.mark.parametrize("missing", ["capture_target", "translate_region", "instruction", "dialogue_screen"])
def test_required_profile_items(make, missing):
    with pytest.raises(ConfigError) as caught:
        make(profile=profile_data(**{missing: ...})).load("game")
    assert items(caught.value) == [missing]


@pytest.mark.parametrize(
    "changes, item",
    [
        ({"capture_target": {"kind": "window"}}, "capture_target.process_name"),
        ({"capture_target": {"kind": "monitor"}}, "capture_target.monitor"),
        ({"capture_target": {"kind": "screen"}}, "capture_target.kind"),
        ({"capture_target": {"kind": "monitor", "monitor": 1, "base_size": [2560]}}, "capture_target.base_size"),
        ({"translate_region": {**AREA, "width": 0.95}}, "translate_region"),
        ({"translate_region": {"x": 0, "y": 0, "width": 1}}, "translate_region.height"),
        ({"translate_region": {"parts": []}}, "translate_region.parts"),
        ({"translate_region": {"parts": [{**AREA, "rotate": 45}]}}, "translate_region.parts[0].rotate"),
        ({"dialogue_screen": {}}, "dialogue_screen.text_area"),
        ({"instruction": "  "}, "instruction"),
    ],
)
def test_bad_profile_values_name_the_item(make, changes, item):
    with pytest.raises(ConfigError) as caught:
        make(profile=profile_data(**changes)).load("game")
    assert item in items(caught.value)


def test_nested_marker_error_has_full_path(make):
    data = profile_data()
    data["dialogue_screen"]["progress_icon"] = {"area": {**AREA, "x": -1}, "min_vivid_ratio": 0}
    with pytest.raises(ConfigError) as caught:
        make(profile=data).load("game")
    assert set(items(caught.value)) == {
        "dialogue_screen.progress_icon.area",
        "dialogue_screen.progress_icon.min_vivid_ratio",
    }


@pytest.mark.parametrize("body", ["a: [1", "- 1\n- 2\n", "just text"])
def test_broken_yaml_names_the_file(make, body):
    with pytest.raises(ConfigError, match="profile.yaml"):
        make(profile=body).load("game")
    with pytest.raises(ConfigError, match="settings.yaml"):
        make(settings=body).load("game")


def test_new_profile_works_without_engine_change(make):
    make()
    store = make(
        name="other_game",
        profile=profile_data(
            name="다른 게임",
            capture_target={"kind": "monitor", "monitor": 2, "base_size": [1920, 1080]},
            translate_region={"parts": [{**AREA, "rotate": 90}, AREA]},
            glossary_path="glossary.yaml",
        ),
    )
    _, profile = store.load("other_game")
    assert store.profiles() == ["game", "other_game"]
    assert profile.name == "다른 게임" and profile.capture_target.base_size == (1920, 1080)
    assert isinstance(profile.translate_region, StackedRegion)
    assert [p.rotate for p in profile.translate_region.parts] == [90, 0]
    assert profile.glossary_path == "glossary.yaml"


def test_shipped_files_are_valid_and_match_defaults():
    store = ConfigStore(ROOT / "config" / "settings.yaml", ROOT / "profiles")
    settings, profile = store.load("sdr2")
    assert settings == Settings()  # 파일에 적힌 값 = 코드의 기본값
    assert profile.capture_target.process_name == "DR2_us.exe" and profile.scale == 0.5
    assert isinstance(profile.dialogue_screen.text_area, RegionSpec)


def test_hotkey_names():
    assert (parse_hotkey("F9").modifiers, parse_hotkey("F9").vk) == (0, 0x78)
    combo = parse_hotkey("Ctrl + shift+T")
    assert (combo.modifiers, combo.vk) == (0x6, ord("T"))
    for bad in ("", "F99", "Win+F9", "Ctrl+"):
        with pytest.raises(ValueError):
            parse_hotkey(bad)


def test_context_lines_are_limited(make):
    assert make(settings="context:\n  lines: 20\n").load("game")[0].context.lines == 20
    with pytest.raises(ConfigError) as caught:
        make(settings="context:\n  lines: 21\n").load("game")
    assert items(caught.value) == ["context.lines"] and "20 이하" in str(caught.value)


def panel_data(**changes):
    data = {
        "name": "도움말", "type": "menu", "marks": [{**AREA, "color": [1, 2, 3]}], "region": dict(AREA), "text_area": dict(AREA),
    }  # fmt: skip
    return {k: v for k, v in (data | changes).items() if v is not ...}


def test_panels_are_optional_and_read_with_defaults(make):
    assert make().load("game")[1].panels == ()
    full = panel_data(name="선물", type="item", note="N", stable_s=1, scale=0.8,
                      marks=[{**AREA, "color": [1, 2, 3], "tolerance": 5, "min_ratio": 0.5}])  # fmt: skip
    first, second = make(profile=profile_data(panels=[panel_data(), full])).load("game")[1].panels
    assert (first.name, first.type, first.note, first.stable_s, first.scale) == ("도움말", "menu", "", 0.5, None)
    assert (first.marks[0].color, first.marks[0].tolerance, first.marks[0].min_ratio) == ((1, 2, 3), 16, 0.9)
    assert (second.note, second.stable_s, second.scale) == ("N", 1.0, 0.8)
    assert (second.marks[0].tolerance, second.marks[0].min_ratio) == (5, 0.5)


@pytest.mark.parametrize(
    "panels, item",
    [
        ("help", "panels"),
        (["help"], "panels[0]"),
        ([panel_data(name=...)], "panels[0].name"),
        ([panel_data(type="dialogue")], "panels[도움말].type"),
        ([panel_data(marks=[])], "panels[도움말].marks"),
        ([panel_data(marks=[dict(AREA)])], "panels[도움말].marks[0].color"),
        ([panel_data(marks=[{**AREA, "color": [1, 2, 256]}])], "panels[도움말].marks[0].color"),
        ([panel_data(marks=[{**AREA, "x": 2, "color": [1, 2, 3]}])], "panels[도움말].marks[0]"),
        ([panel_data(text_area=...)], "panels[도움말].text_area"),
        ([panel_data(region={**AREA, "y": 2})], "panels[도움말].region"),
        ([panel_data(colour=1)], "panels[도움말].colour"),
        ([panel_data(), panel_data()], "panels[도움말].name"),
    ],
)
def test_bad_panel_names_the_screen_and_the_item(make, panels, item):
    with pytest.raises(ConfigError) as caught:
        make(profile=profile_data(panels=panels)).load("game")
    assert items(caught.value) == [item]
