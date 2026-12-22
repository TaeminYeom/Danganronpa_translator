"""정보 화면 번역 1건의 처리와 저장 · 표시 시험 (AC-19-2, AC-20-2, BR-U4-24, 27, 34 ~ 37, 40 ~ 44, PU4-C2, R1, NFR-U4-24)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from screen_translator.config.models import ReviewSettings
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, Trigger
from screen_translator.pipeline.translate_job import RequestSetup
from screen_translator.storage.text_files import format_record
from screen_translator.translation.model_client import ModelTimeout
from tests.fakes import ok_response
from tests.panels import BLUE, HELP, ITEMS, panel_screen
from tests.screens import PROFILE
from tests.test_translate_job import BAD, BYE, GLOSSARY, HELLO, Rig, reply, rig, verdict  # noqa: F401  (rig = fixture)

MENU, MENU2, GIFT = panel_screen("ITEM 1"), panel_screen("ITEM 7"), panel_screen("GIFT", side=BLUE)
VISIT = -1


def panel_reply(translation="초고교급 도감\n설명", source="超高校級図鑑\n説明", **values):
    body = {"source": source, "translation": translation} | values
    return replace(ok_response(json.dumps(body, ensure_ascii=False)), input_tokens=5000)


@pytest.fixture
def menus(rig):  # noqa: F811
    def build(*script, panels=(HELP, ITEMS), **options) -> Rig:
        made = rig(*script, **options)
        made.config = replace(made.config, profile=replace(PROFILE, panels=panels))
        use(made, made.config)
        return made

    return build


def use(r: Rig, config) -> None:
    """설정을 바꾼다. 깨우기와 모델 준비 요청은 이 시험의 관심이 아니어서 여기서 끝낸다."""
    r.worker.configure(config)
    r.worker._apply_config()
    r.worker._gate.prepared()
    r.slots.take(0)


def show(r: Rig, image=MENU, spec=HELP, trigger=Trigger.AUTO, visit=VISIT):
    return r.run(image, trigger, visit, screen_type=spec.type, panel=spec.name, on_dialogue=False)


def unknown(r: Rig, image=MENU, dialogue_id=None, **values):
    return r.run(image, Trigger.MANUAL, dialogue_id, screen_type="unknown", on_dialogue=False, **values)


def test_menu_is_translated_shown_and_saved_without_a_speaker(menus):
    r = menus(reply(), panel_reply(speaker_source="ウサミ", speaker_translation="우사미"), reply("다음", source="次だ"))
    r.run()
    outcome = show(r)
    messages, options, _ = r.client.calls[1]
    assert options.max_tokens == 1536 and r.client.calls[0][1].max_tokens == 512
    assert "Previous dialogue" not in messages[0].text and "超高校級 = 초고교급" in messages[0].text
    assert outcome.screen_type == "menu" and outcome.result.speaker_translation == ""
    line = r.board.lines[-1]
    assert (line.translation, line.speaker_text) == ("초고교급 도감\n설명", "")
    record = r.records()[-1]
    assert (record.screen_type, record.speaker) == ("menu", "")
    assert "(메뉴)\n  超高校級図鑑" in format_record(record) and "화자 미확인" not in format_record(record)
    r.run(BYE, dialogue_id=2)
    assert "図鑑" not in r.text() and "超高校級だ -> 초고교급이다" in r.text()  # 문맥에는 대사만


def test_item_and_failed_records_name_the_screen(menus):
    r = menus(panel_reply(), ModelTimeout("slow"))
    show(r, GIFT, ITEMS)
    assert r.records()[-1].screen_type == "item" and "(아이템)" in format_record(r.records()[-1])
    outcome = show(r, MENU, visit=-2)
    assert outcome.error_kind is ErrorKind.TIMEOUT and r.failed == [-2]


def test_candidates_are_not_collected_and_mismatch_is_recorded(menus):
    r = menus(panel_reply("도감 “새 말”", source="超高校級図鑑『新語』"))
    outcome = show(r)
    assert outcome.candidates == () and [m.source for m in outcome.mismatches] == ["超高校級"]
    assert len(r.records()[-1].mismatches) == 1


def test_moving_the_selection_replaces_the_line_and_a_new_visit_adds_one(menus):
    r = menus(reply("대사"), panel_reply("1"), panel_reply("7"), reply("대사 2"), panel_reply("선물"))
    r.run()
    show(r)
    show(r, MENU2)
    assert r.shown() == ["대사", "7"]
    r.run(BYE, dialogue_id=2)
    show(r, GIFT, ITEMS, visit=-2)
    assert r.shown() == ["대사", "7", "대사 2", "선물"]


def test_failure_keeps_the_translation_on_screen(menus):
    r = menus(panel_reply("1"), BAD, BAD)
    show(r)
    assert show(r, MENU2).kind is OutcomeKind.FAILED
    assert r.shown() == ["1"] and r.board.status.is_error


def test_seen_menu_is_shown_from_the_cache_until_its_definition_changes(menus):
    r = menus(panel_reply("1"), panel_reply("7"), panel_reply("새로"), panel_reply("또"))
    show(r)
    show(r, MENU2)
    again = show(r)
    assert again.from_cache and again.result.translation == "1" and len(r.client.calls) == 2
    assert not show(r, trigger=Trigger.MANUAL).from_cache  # F9 는 새로 번역
    use(r, replace(r.config, profile=replace(PROFILE, panels=(replace(HELP, note="new"), ITEMS))))
    assert show(r).result.translation == "또"


def test_changing_a_panel_keeps_the_dialogue_cache(menus):
    r = menus(reply())
    r.run()
    use(r, replace(r.config, profile=replace(PROFILE, panels=())))
    assert r.run().from_cache
    # U3 에서 쌓은 캐시의 조건 값 그대로 (NFR-U4-24)
    setup = RequestSetup(r.config)
    dialogue = setup.registry.get("dialogue")
    values = (PROFILE.translate_region, PROFILE.scale, dialogue.instruction)
    assert setup.request_id == hashlib.sha256(repr(values).encode()).hexdigest()[:16]


def test_unknown_screen_is_shown_by_the_kind_from_the_model(menus):
    r = menus(panel_reply(screen_type="evidence"), panel_reply(screen_type="dialogue", speaker_source="ウサミ"), reply("최종"))
    assert unknown(r).screen_type == "evidence"
    assert r.board.lines[-1].speaker_text == "" and r.records()[-1].screen_type == "evidence"
    assert r.store.find("sdr2", r.worker._setup.shape(MENU)) == []  # 캐시에 넣지 않음
    typing = unknown(r, HELLO, 5, partial=True)
    assert (typing.screen_type, r.board.lines[-1].speaker_text) == ("dialogue", "우사미")
    r.run(HELLO, dialogue_id=5)
    assert r.shown() == ["초고교급 도감\n설명", "최종"]  # 다 나타난 뒤의 자동 번역이 같은 줄을 바꿈
    assert "Previous dialogue" not in r.text()  # 모르는 화면은 문맥에 넣지 않음


def test_unknown_screen_without_text_and_with_an_error(menus):
    r = menus(panel_reply("", "", screen_type="none"), BAD, BAD)
    assert unknown(r).kind is OutcomeKind.EMPTY and r.board.status.text == "대사 없음" and r.records() == []
    assert unknown(r).kind is OutcomeKind.FAILED and r.records()[-1].screen_type == "unknown"


def test_removed_definition_falls_back_to_the_unknown_request(menus):
    r = menus(panel_reply(screen_type="item"), panels=())
    outcome = show(r)
    assert outcome.screen_type == "item" and "First decide what kind of screen" in r.text()


@pytest.mark.parametrize("screen", [show, unknown])
def test_review_loop_and_improve_use_the_same_request(menus, screen):
    r = menus(panel_reply("틀림"), panel_reply("초고교급 2"), verdict(True), panel_reply("초고교급 3"), panel_reply("초고교급 4"))
    r.config = replace(r.config, settings=replace(r.config.settings, review=ReviewSettings(True, 2)))
    use(r, r.config)
    outcome = screen(r)
    assert outcome.retry_count == 1 and r.shown() == ["초고교급 2"]  # 용어집 표기가 빠져 다시 번역
    first = r.text(0)
    assert r.text(1).startswith(first) and "review this Korean" in r.text(2) and r.text(2).startswith(first)
    for text in ("초고교급 3", "초고교급 4"):
        target = r.last.current
        r.run(target.frame.image, Trigger.IMPROVE, target.dialogue_id, target=target,
              screen_type=target.screen_type, panel=target.panel)  # fmt: skip
        assert r.text().startswith(first) and r.shown() == [text]
    assert {options.max_tokens for _, options, _ in r.client.calls} == {1536}
    if screen is show:
        assert show(r).from_cache and r.shown() == ["초고교급 4"]
    assert r.worker._context.recent(None) == [] and GLOSSARY is r.config.glossary
