"""RuntimeConfig · 단축키 · 이름 위치 설정 시험 (AC-12-3, BR-U3-01, 70, 78, 80, PU3-SE1)."""

from __future__ import annotations

import pytest

from screen_translator.config.models import Settings
from screen_translator.config.runtime import RuntimeConfig
from screen_translator.config.store import ConfigError
from tests.screens import PROFILE, SETTINGS
from tests.test_config_store import AREA, items, make, profile_data  # noqa: F401

KEY = "sk-fake-key-for-test"


def test_default_hotkeys():
    keys = Settings().hotkeys
    assert (keys.toggle_auto.text, keys.translate_now.text, keys.improve.text, keys.toggle_source.text) == (
        "F8", "F9", "Shift+F9", "F10",
    )  # fmt: skip


@pytest.mark.parametrize(
    "body, item",
    [
        ("  toggle_auto: F7\n  toggle_source: F7\n", "hotkeys.toggle_source"),
        ("  toggle_auto: F9\n", "hotkeys.toggle_auto"),  # 적지 않은 기본값과 겹침 → 적은 쪽을 알림
        ("  improve: Ctrl+Shift+T\n  toggle_auto: shift + ctrl + t\n", "hotkeys.improve"),
    ],
)
def test_same_key_for_two_actions_is_an_error(make, body, item):  # noqa: F811
    with pytest.raises(ConfigError) as caught:
        make(settings="hotkeys:\n" + body).load("game")
    assert items(caught.value) == [item] and "같은 단축키" in str(caught.value)


def test_swapped_keys_are_fine(make):  # noqa: F811
    settings, _ = make(settings="hotkeys:\n  toggle_auto: F9\n  translate_now: F8\n").load("game")
    assert (settings.hotkeys.toggle_auto.text, settings.hotkeys.translate_now.text) == ("F9", "F8")


def test_speaker_places_are_optional_but_checked(make):  # noqa: F811
    assert not make().load("game")[1].dialogue_screen.can_compare_speaker
    data = profile_data()
    data["dialogue_screen"] |= {"speaker_box": {"area": AREA, "min_vivid_ratio": 0.3}, "speaker_line": AREA}
    assert make(profile=data).load("game")[1].dialogue_screen.can_compare_speaker
    data["dialogue_screen"] |= {"speaker_box": {"area": AREA}, "speaker_line": {**AREA, "x": 0.9}}
    with pytest.raises(ConfigError) as caught:
        make(profile=data).load("game")
    assert set(items(caught.value)) == {
        "dialogue_screen.speaker_box.min_vivid_ratio", "dialogue_screen.speaker_line",
    }  # fmt: skip
    assert PROFILE.dialogue_screen.can_compare_speaker  # 실제 프로필


def test_one_file_can_be_read_alone(make):  # noqa: F811
    store = make(settings="display:\n  lines: 0\n")
    assert store.read_profile("game").name == "game"
    with pytest.raises(ConfigError) as caught:
        store.read_settings()
    assert items(caught.value) == ["display.lines"]


def test_key_is_never_printed():
    config = RuntimeConfig("sdr2", SETTINGS, PROFILE, api_key=KEY)
    assert KEY not in repr(config) and KEY not in repr(config.endpoint) and config.endpoint.api_key == KEY
    assert config.local and config.options.temperature == 0.1
