"""결과 처리 시험 (기능 설계 흐름 3, PU2-R3, SE1, NFR-U2-04, 31, 40)."""

from __future__ import annotations

import statistics
import time
from datetime import datetime
from pathlib import Path

import pytest

from screen_translator.glossary.glossary import Glossary, GlossaryEntry, Mismatch
from screen_translator.glossary.loader import load_glossary
from screen_translator.handlers.parsing import TranslationResult
from screen_translator.pipeline import result_processor
from screen_translator.pipeline.result_processor import ResultProcessor
from screen_translator.translation.context import ContextMemory

NOW = datetime(2026, 12, 22, 12, 0)
SDR2 = Path(__file__).resolve().parent.parent / "profiles" / "sdr2" / "glossary.yaml"
GLOSSARY = Glossary(
    [
        GlossaryEntry("person", "田中 眼蛇夢", "타나카 간다무", ("タナカ ガンダム",), {"田中": "타나카"}),
        GlossaryEntry("term", "超高校級", "초고교급"),
    ]
)
RESULT = TranslationResult(
    "タナカ ガンダム", "타나카 건담", "超高校級の秘技“田中キングダム”だ！", '초고교급 비기 "다나카 킹덤"이다!'
)


@pytest.fixture
def memory():
    return ContextMemory()


def test_full_flow(memory):
    done = ResultProcessor(memory).process(RESULT, GLOSSARY, seen_at=NOW, dialogue_id=4)
    assert done.result.speaker_translation == "타나카 간다무"
    assert (done.result.source, done.result.translation) == (RESULT.source, RESULT.translation)
    assert done.mismatches == (Mismatch("田中", "타나카"),)
    assert [(c.source, c.translation) for c in done.candidates] == [("田中キングダム", "다나카 킹덤")]
    (entry,) = memory.recent()
    assert (entry.speaker, entry.source, entry.dialogue_id) == ("타나카 간다무", RESULT.source, 4)


def test_partial_line_only_gets_speaker_and_check(memory):
    done = ResultProcessor(memory).process(RESULT, GLOSSARY, seen_at=NOW, partial=True)
    assert done.result.speaker_translation == "타나카 간다무" and done.mismatches
    assert done.candidates == () and memory.recent() == []


def test_no_dialogue_is_ignored(memory):
    empty = TranslationResult("タナカ ガンダム", "타나카 건담", "", "")
    done = ResultProcessor(memory).process(empty, GLOSSARY, seen_at=NOW)
    assert done.result is empty and done.mismatches == done.candidates == () and memory.recent() == []


def test_without_glossary(memory):
    done = ResultProcessor(memory).process(RESULT, None, seen_at=NOW)
    assert done.result == RESULT and done.mismatches == () and len(done.candidates) == 2
    assert memory.recent()[0].speaker == "타나카 건담"


def test_speaker_without_korean_uses_the_original_in_context(memory):
    ResultProcessor(memory).process(TranslationResult("ウサミ", "", "はい", "네"), None, seen_at=NOW)
    assert memory.recent()[0].speaker == "ウサミ"


@pytest.mark.parametrize("broken", ["speaker", "check", "candidates", "context"])
def test_one_broken_step_does_not_stop_the_rest(broken, memory, monkeypatch, caplog):
    def fail(*_args, **_kwargs):
        raise ValueError(f"내용이 든 예외 {RESULT.source}")

    target = {
        "speaker": (result_processor, "shown_speaker"),
        "check": (Glossary, "check"),
        "candidates": (result_processor.CandidateCollector, "extract"),
        "context": (memory, "add"),
    }[broken]
    monkeypatch.setattr(*target, fail)
    done = ResultProcessor(memory).process(RESULT, GLOSSARY, seen_at=NOW)

    assert done.result.translation == RESULT.translation
    assert done.result.speaker_translation == ("타나카 건담" if broken == "speaker" else "타나카 간다무")
    assert bool(done.mismatches) is (broken != "check")
    assert bool(done.candidates) is (broken != "candidates")
    assert len(memory.recent()) == (0 if broken == "context" else 1)
    assert len(caplog.records) == 1 and "ValueError" in caplog.text
    assert "キングダム" not in caplog.text and "내용이 든" not in caplog.text  # 대사는 남기지 않음


def test_fast_enough_with_a_glossary_twice_as_large():
    entries = load_glossary(SDR2).entries()
    doubled = [GlossaryEntry(e.category, f"{e.source}弐", f"{e.target} 둘") for e in entries]
    extra = [GlossaryEntry("term", f"架空{i}", f"가공 {i}") for i in range(100)]
    glossary = Glossary([*entries, *doubled, *extra])
    processor = ResultProcessor(ContextMemory(20))
    spent = []
    for i in range(50):
        start = time.perf_counter()
        processor.process(RESULT, glossary, seen_at=NOW, dialogue_id=i)
        spent.append(time.perf_counter() - start)
    assert statistics.median(spent) < 0.010
