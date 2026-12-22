"""번역 1건의 처리와 저장 · 수동 재번역 시험 (AC-08-1, AC-09-1, 2, AC-11-1, AC-13-1, 3, AC-16-1, AC-17-2, 3,
BR-U3-20 ~ 33, 60 ~ 69, 74, 75, 94, 100 ~ 108). 스레드 없이 worker.step 으로."""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from screen_translator.capture.source import Frame
from screen_translator.config.models import ContextSettings, ReviewSettings, ServerSettings
from screen_translator.config.runtime import RuntimeConfig
from screen_translator.display.board import DisplayBoard, DisplayOptions
from screen_translator.display.messages import DisplayQueue, OptionsUpdate, StatusKind, StatusUpdate
from screen_translator.glossary.glossary import Glossary, GlossaryEntry
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationJob, TranslationOutcome, Trigger
from screen_translator.pipeline.last_dialogue import LastDialogueHolder
from screen_translator.pipeline.server_gate import Action
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.worker import TranslationWorker
from screen_translator.storage.records import IMPROVE
from screen_translator.storage.store import TranslationStore
from screen_translator.storage.text_files import RecordKeeper, TextFiles
from screen_translator.translation.model_client import ModelTimeout, ModelUnavailable
from tests.fakes import FakeClock, FakeModelClient, ok_response
from tests.screens import PROFILE, SETTINGS
from tests.test_shape import line_screen

GLOSSARY = Glossary(
    [
        GlossaryEntry("person", "宇佐美", "우사미", speaker=("ウサミ",), speech="귀엽게"),
        GlossaryEntry("term", "超高校級", "초고교급"),
    ]
)
HELLO, BYE = line_screen("HELLO"), line_screen("BYEBYE")


def reply(translation="초고교급이다", source="超高校級だ", speaker="ウサミ", **changes):
    body = {"speaker_source": speaker, "speaker_translation": "토끼", "source": source, "translation": translation}
    return replace(ok_response(json.dumps(body, ensure_ascii=False)), input_tokens=5000, **changes)


def verdict(ok, reason=""):
    return replace(ok_response(json.dumps({"ok": ok, "reason": reason})), input_tokens=5000)


BAD = ok_response("sorry")


class Rig:
    def __init__(self, tmp_path, *script, review=False, retries=1, config=None):
        settings = replace(SETTINGS, review=ReviewSettings(review, retries))
        self.config = config or RuntimeConfig("sdr2", settings, PROFILE, GLOSSARY)
        self.clock, self.client = FakeClock(), FakeModelClient(script)
        self.slots, self.display, self.last = JobSlots(), DisplayQueue(), LastDialogueHolder()
        self.store = TranslationStore(tmp_path / "data" / "translations.db")
        self.failed, self.endpoints = [], []
        self.worker = TranslationWorker(
            config=self.config, slots=self.slots, client=self.client,
            keeper=RecordKeeper(self.store, TextFiles(tmp_path / "data")), display=self.display, last=self.last,
            can_connect=lambda url: True, on_failed=self.failed.append, use_endpoint=self.endpoints.append,
            clock=self.clock,
        )  # fmt: skip
        self.worker._gate.prepared()
        self.board = DisplayBoard(DisplayOptions())
        self.count = 0

    def put(self, image=HELLO, trigger=Trigger.AUTO, dialogue_id=1, **values):
        self.count += 1
        frame = Frame(self.count, image, self.clock())
        self.slots.put(TranslationJob(self.count, trigger, frame, self.clock(), dialogue_id, **values))

    def step(self) -> list:
        self.worker.step(0)
        messages = self.display.drain()
        for message in messages:
            self.board.apply(message)
        return messages

    def run(self, image=HELLO, trigger=Trigger.AUTO, dialogue_id=1, **values) -> TranslationOutcome:
        self.put(image, trigger, dialogue_id, **values)
        return next(m for m in self.step() if isinstance(m, TranslationOutcome))

    def improve(self, target=None) -> TranslationOutcome:
        target = target or self.last.current
        return self.run(target.frame.image, Trigger.IMPROVE, target.dialogue_id, target=target)

    def records(self):
        return list(self.store.records("sdr2"))

    def text(self, index=-1) -> str:
        return self.client.calls[index][0][0].text

    def shown(self):
        return [line.translation for line in self.board.lines]


@pytest.fixture
def rig(tmp_path):
    made = []

    def build(*script, **options):
        made.append(Rig(tmp_path, *script, **options))
        return made[-1]

    yield build
    for item in made:
        item.store.close()


# ------------------------------------------------------------ 용어집 · 문맥


def test_glossary_context_and_shown_name(rig):
    r = rig(reply(), reply("다음", source="次だ"))
    outcome = r.run()
    assert outcome.result.speaker_translation == "우사미"  # 모델의 '토끼' 가 아니라 용어집 표기
    assert "超高校級 = 초고교급" in r.text() and "Previous dialogue" not in r.text()
    r.run(BYE, dialogue_id=2)
    assert "우사미: 超高校級だ -> 초고교급이다" in r.text()
    assert [rec.speaker for rec in r.records()] == ["우사미"] * 2


def test_prepare_uses_the_same_prefix(rig):
    r = rig(reply(), reply())
    r.worker._gate.reset(local=True)
    r.step()
    r.run()
    assert r.text(0) == r.text(1)


def test_dropped_text_is_shown_and_not_cached(rig):
    r = rig(replace(reply(), input_tokens=100), reply(), reply())
    outcome = r.run()
    assert outcome.text_dropped and "용어집이 적용되지 않음" in r.board.status.text
    assert not r.run().from_cache and "준비됨" in r.board.status.text  # 다시 번역했고 정상
    assert len(r.client.calls) == 2


# ------------------------------------------------------------ 캐시


def test_cache_hit_needs_no_model_and_is_recorded(rig):
    r = rig(reply(), reply("다음", source="次だ"), reply("그다음", source="次だ"))
    r.run()
    r.run(BYE, dialogue_id=2)
    hit = r.run(HELLO, dialogue_id=3)
    assert hit.from_cache and hit.result.translation == "초고교급이다" and len(r.client.calls) == 2
    assert StatusKind.TRANSLATING not in r.board._active and "준비됨" in r.board.status.text
    assert [rec.from_cache for rec in r.records()] == [False, False, True]
    r.run(line_screen("NEXT"), dialogue_id=4)
    assert r.text().index("次だ") < r.text().rindex("超高校級だ -> ")  # 저장된 번역도 문맥에 들어감


def test_f9_always_translates_and_replaces_the_cache(rig):
    r = rig(reply("틀린 초고교급"), reply("초고교급이야"))
    r.run()
    outcome = r.run(trigger=Trigger.MANUAL)
    assert not outcome.from_cache and len(r.client.calls) == 2 and r.shown() == ["초고교급이야"]
    assert r.run().result.translation == "초고교급이야" and len(r.client.calls) == 2


@pytest.mark.parametrize("values", [{"partial": True}, {"on_dialogue": False}])
def test_partial_and_menu_results_stay_out(rig, values):
    r = rig(reply(), reply("『금구』", source="『禁句』"), reply("다음", source="次だ"), reply())
    r.run(trigger=Trigger.MANUAL, **values)
    assert r.store.find("sdr2", r.worker._setup.shape(HELLO)) == []
    r.run(BYE, dialogue_id=2, trigger=Trigger.MANUAL, **values)
    assert r.store.candidates("sdr2") == [] and len(r.records()) == 2
    r.run(line_screen("NEXT"), dialogue_id=3)
    assert "Previous dialogue" not in r.text()


def test_failure_and_empty_are_not_cached(rig):
    empty = replace(reply("", source="", speaker=""), input_tokens=5000)
    r = rig(BAD, BAD, empty, reply())
    assert r.run().error_kind is ErrorKind.FORMAT and r.failed == [1]
    assert r.run(trigger=Trigger.MANUAL).kind is OutcomeKind.EMPTY
    assert [rec.status for rec in r.records()] == ["FORMAT"]  # "대사 없음" 은 기록하지 않음
    assert not r.run().from_cache


def test_changed_glossary_retranslates_only_affected(rig):
    r = rig(reply(), reply("안녕", source="さようなら", speaker="???"), reply("슈퍼 고교급이다"))
    r.run()
    r.run(BYE, dialogue_id=2)
    changed = Glossary([GLOSSARY.entries()[0], replace(GLOSSARY.entries()[1], target="슈퍼 고교급")])
    r.put(BYE, dialogue_id=3)
    r.worker.configure(replace(r.config, glossary=changed))
    assert r.step() == []  # 깨어나서 설정부터 확인
    assert [m for m in r.step() if isinstance(m, TranslationOutcome)][0].from_cache
    assert not r.run(HELLO, dialogue_id=4).from_cache and "超高校級 = 슈퍼 고교급" in r.text()


def test_ambiguous_match_is_translated_again(rig):
    r = rig(reply(), reply("새로"))
    r.run()
    db = r.store._db
    names = ", ".join(c[1] for c in db.execute("PRAGMA table_info(cache)").fetchall()[1:])
    db.execute(f"INSERT INTO cache SELECT NULL, {names} FROM cache")
    assert not r.run().from_cache
    assert r.run().from_cache  # 하나로 정리됨


# ------------------------------------------------------------ 저장


def test_display_comes_before_saving_and_survives_save_errors(rig, monkeypatch):
    r = rig(reply(), reply("둘"))
    order = []
    show, save = r.display.show_outcome, r.worker._keeper.save
    monkeypatch.setattr(r.display, "show_outcome", lambda o: (order.append("표시"), show(o)))
    monkeypatch.setattr(r.worker._keeper, "save", lambda *a: (order.append("저장"), False)[1])
    r.run()
    assert order == ["표시", "저장"] and r.shown() == ["초고교급이다"]
    assert r.board.status.text == "번역 기록을 저장할 수 없음, 로그 확인"
    monkeypatch.setattr(r.worker._keeper, "save", save)
    r.run(BYE, dialogue_id=2)
    assert "준비됨" in r.board.status.text


def test_candidates_are_saved(rig):
    r = rig(reply("『금구』라고", source="『禁句』だって", speaker="ソニア"))
    r.run()
    assert [c.source for c in r.store.candidates("sdr2")] == ["ソニア", "禁句"]


# ------------------------------------------------------------ 재번역 루프


def test_loop_is_off_by_default(rig):
    r = rig(reply("최고다"))
    assert r.run().retry_count == 0 and len(r.client.calls) == 1
    assert r.records()[0].mismatches[0].source == "超高校級"


def test_rule_failure_retranslates_once_with_the_reason(rig):
    r = rig(reply("최고다"), reply(), review=True)
    outcome = r.run()
    assert outcome.result.translation == "초고교급이다" and outcome.retry_count == 1 and len(r.client.calls) == 2
    assert "최고다" in r.text() and "용어집 표기와 다름" in r.text() and r.text().startswith(r.text(0))
    record = r.records()[0]
    assert record.retry_count == 1 and "용어집" in record.review_reasons[0] and len(r.records()) == 1


def test_model_review_pass_and_fail(rig):
    r = rig(reply(), verdict(True), reply("초고교급 아니다", source="超高校級じゃない"), verdict(False, "뜻이 반대"), reply("초고교급이 아니다"),
            review=True)  # fmt: skip
    assert r.run().retry_count == 0
    outcome = r.run(BYE, dialogue_id=2)
    assert outcome.retry_count == 1 and outcome.reasons == ("뜻이 반대",) and len(r.client.calls) == 5


def test_loop_stops_at_the_limit(rig):
    r = rig(reply("하나"), reply("둘"), reply("셋"), review=True, retries=2)
    outcome = r.run()
    assert (outcome.result.translation, outcome.retry_count, len(r.client.calls)) == ("셋", 2, 3)


def test_failed_review_or_retry_keeps_the_translation(rig):
    r = rig(reply(), ModelTimeout("x"), reply("하나"), ModelUnavailable("x"), review=True)
    first = r.run()
    assert first.kind is OutcomeKind.OK and first.server_failed
    assert r.worker._gate.next_action() is Action.CHECK  # 서버 확인을 시작 (PU3-R6)
    r.worker._gate.prepared()
    second = r.run(BYE, dialogue_id=2)
    assert second.result.translation == "하나" and second.retry_count == 0 and second.kind is OutcomeKind.OK


def test_format_retry_is_shared_with_the_loop(rig):
    r = rig(BAD, reply("하나"), BAD, review=True)
    outcome = r.run()
    assert outcome.result.translation == "하나" and outcome.retried and len(r.client.calls) == 3


def test_partial_dialogue_is_not_reviewed(rig):
    r = rig(reply("하나"), review=True)
    r.run(trigger=Trigger.MANUAL, partial=True)
    assert len(r.client.calls) == 1


# ------------------------------------------------------------ 수동 재번역


def test_first_and_second_press(rig):
    r = rig(reply(), reply("초고교급이야"), reply("바로 초고교급"), reply("다음", source="次だ"))
    r.run()
    first = r.improve()
    assert r.shown() == ["초고교급이야"] and first.result.speaker_translation == "우사미"
    assert "already correct" in r.text() and r.client.calls[-1][1].temperature == 0.1
    r.improve()
    assert r.shown() == ["바로 초고교급"] and r.client.calls[-1][1].temperature == 0.8
    assert "1. 초고교급이다\n2. 초고교급이야" in r.text()
    assert [rec.trigger for rec in r.records()][1:] == [IMPROVE] * 2
    # 문맥과 캐시도 바뀜
    assert r.run(dialogue_id=9).from_cache and r.shown()[-1] == "바로 초고교급"
    r.run(BYE, dialogue_id=10)
    assert "초고교급이다" not in r.text()


def test_unchanged_result_tells_and_moves_to_rewording(rig):
    r = rig(reply(), reply("초고교급 이다"), reply("다른 초고교급"))
    r.run()
    assert r.improve().unchanged and r.shown() == ["초고교급이다"]
    assert r.board.status.text == "고칠 곳을 찾지 못함, 한 번 더 누르면 다른 표현으로 번역"
    r.improve()
    assert "must differ" in r.text() and r.shown() == ["다른 초고교급"] and "준비됨" in r.board.status.text


def test_rule_problems_are_sent_and_recorded(rig):
    r = rig(reply("최고다"), reply())
    r.run()
    r.improve()
    assert "超高校級 = 초고교급" in r.text().split("Problems found")[1]
    assert "용어집" in r.records()[-1].review_reasons[0]


def test_failed_improvement_keeps_the_line_and_the_dialogue(rig):
    r = rig(reply(), BAD, BAD, reply("초고교급이야"))
    r.run()
    assert r.improve().kind is OutcomeKind.FAILED
    assert r.shown() == ["초고교급이다"] and "번역 실패" in r.board.status.text and r.failed == []
    assert r.last.current.presses == 0
    r.improve()
    assert r.shown() == ["초고교급이야"] and "already correct" in r.text()


def test_target_is_the_dialogue_at_the_moment_of_pressing(rig):
    r = rig(reply(), reply("다음", source="次だ"), reply("초고교급이야"))
    r.run()
    pressed = r.last.current
    r.run(BYE, dialogue_id=2)
    outcome = r.improve(pressed)
    assert r.shown() == ["초고교급이야", "다음"] and outcome.line_id == pressed.line_id
    assert "次だ" not in r.text()  # 그 대사 뒤의 대사는 넣지 않음
    assert r.last.current.dialogue_id == 2  # 최근 대사는 그대로


def test_line_already_gone_is_not_added_again(rig):
    r = rig(reply(), reply("초고교급이야"))
    r.run()
    r.board.lines.clear()
    r.improve()
    assert r.shown() == []


def test_press_during_translation_continues_from_the_new_result(rig):
    r = rig(reply(), reply("초고교급이야"), reply("또 초고교급"))
    r.run()
    pressed = r.last.current
    r.improve(pressed)
    r.improve(pressed)  # 첫 재번역이 끝나기 전에 누른 것
    assert "2. 초고교급이야" in r.text() and r.shown() == ["또 초고교급"]


def test_menu_result_changes_only_the_line(rig):
    r = rig(reply(), reply("초고교급이야"))
    r.run(trigger=Trigger.MANUAL, on_dialogue=False, dialogue_id=None)
    r.improve()
    assert r.shown() == ["초고교급이야"] and r.store.find("sdr2", r.worker._setup.shape(HELLO)) == []
    assert r.worker._context.recent() == []


def test_no_target_after_a_failed_dialogue(rig):
    r = rig(reply(), BAD, BAD, BAD, BAD)
    r.run()
    r.run(trigger=Trigger.MANUAL)  # 같은 대사: 이전 번역이 창에 남음
    assert r.last.current is not None and r.shown() == ["초고교급이다"]
    r.run(BYE, dialogue_id=2)
    assert r.last.current is None  # 최근 줄이 "(번역 실패)"


def test_temperature_is_not_sent_when_turned_off(rig, tmp_path):
    settings = replace(SETTINGS, generation=replace(SETTINGS.generation, temperature=None))
    r = rig(reply(), reply("하나 초고교급"), reply("둘 초고교급"), config=RuntimeConfig("sdr2", settings, PROFILE, GLOSSARY))
    r.run()
    r.improve()
    r.improve()
    assert [call[1].temperature for call in r.client.calls] == [None] * 3


# ------------------------------------------------------------ 설정 바꾸기


def configure(r, **changes):
    r.config = replace(r.config, **changes)
    r.worker.configure(r.config)
    return r.step()


def with_server(r, **values):
    return replace(r.config.settings, server=ServerSettings(**values))


def test_context_size_changes_from_the_next_translation(rig):
    r = rig(reply(), reply("다음", source="次だ"), reply("셋", source="三"))
    r.run()
    r.worker._gate.prepared()
    configure(r, settings=replace(r.config.settings, context=ContextSettings(0)))
    r.run(BYE, dialogue_id=2)
    assert "Previous dialogue" not in r.text() and r.worker._gate.next_action() is Action.TRANSLATE


def test_glossary_change_warms_up_only_without_waiting_jobs(rig):
    r = rig(reply(), reply())
    new = Glossary([*GLOSSARY.entries(), GlossaryEntry("term", "希望", "희망")])
    configure(r, glossary=new)
    assert "希望 = 희망" in r.text() and r.client.calls[-1][2] == 300  # 준비 요청
    r.put()
    configure(r, glossary=GLOSSARY)
    assert r.worker._gate.next_action() is Action.TRANSLATE
    r.step()
    assert len(r.client.calls) == 2 and "希望" not in r.text()


def test_server_change_switches_connection_then_prepares(rig):
    r = rig(reply(), reply())
    messages = configure(r, settings=with_server(r, model="other"))
    assert [e.model for e in r.endpoints] == ["other"] and r.client.calls[-1][2] == 300
    assert StatusUpdate(StatusKind.PREPARING_MODEL) in messages
    configure(r, settings=with_server(r, base_url="https://example.invalid/v1"), api_key="fake")
    assert r.worker._gate.next_action() is Action.TRANSLATE and len(r.client.calls) == 1  # 외부는 준비하지 않음
    r.client._script = [reply()] * 9
    messages = configure(r, settings=with_server(r))
    assert OptionsUpdate({"external_server": False, "base_url": ServerSettings().base_url}) in messages


def test_only_the_last_of_several_changes_is_used(rig):
    r = rig(reply())
    r.worker._gate.reset(local=False)
    for lines in (1, 2, 5):
        r.worker.configure(replace(r.config, settings=replace(r.config.settings, context=ContextSettings(lines))))
    r.step()
    assert r.worker._context._size == 5
