"""직전 대사 시험 (BR-U2-40 ~ 47, AC-11-1, AC-11-2)."""

from __future__ import annotations

import pytest

from screen_translator.translation.context import KEEP, ContextEntry, ContextMemory


def line(source, dialogue_id=None, translation="번역"):
    return ContextEntry("우사미", source, translation, dialogue_id)


def filled(*entries, size=3):
    memory = ContextMemory(size)
    for entry in entries:
        memory.add(entry)
    return memory


def sources(entries):
    return [e.source for e in entries]


def test_recent_returns_last_lines_oldest_first():
    memory = filled(*(line(f"大{i}", i) for i in range(5)))
    assert sources(memory.recent()) == ["大2", "大3", "大4"]


def test_size_can_change_and_zero_means_none():
    memory = filled(*(line(f"大{i}", i) for i in range(30)))
    memory.set_size(0)
    assert memory.recent() == []
    memory.set_size(20)
    assert len(memory.recent()) == 20 and memory.recent()[-1].source == "大29"


@pytest.mark.parametrize("size", [-1, 21])
def test_size_out_of_range(size):
    with pytest.raises(ValueError):
        ContextMemory(size)


def test_same_number_is_replaced_in_place():
    memory = filled(line("一", 1), line("二", 2), line("三", 3), line("一改", 1, "새 번역"))
    assert sources(memory.recent()) == ["一改", "二", "三"]


def test_dialogue_being_translated_is_left_out():
    memory = filled(*(line(f"大{i}", i) for i in range(6)))
    assert sources(memory.recent(exclude_id=5)) == ["大2", "大3", "大4"]
    assert sources(memory.recent(exclude_id=4)) == ["大1", "大2", "大3"]  # 그 앞의 3개
    assert sources(memory.recent(exclude_id=0)) == []
    assert sources(memory.recent(exclude_id=99)) == ["大3", "大4", "大5"]


def test_without_number_same_or_longer_text_replaces_the_last_line():
    memory = filled(line("前"), line("だけど…"), line("だけど…俺は\n行く"), line("だけど… 俺は行く", translation="최종"))
    assert sources(memory.recent()) == ["前", "だけど… 俺は行く"]
    assert memory.recent()[-1].translation == "최종"


def test_without_number_only_the_last_line_is_compared():
    memory = filled(line("はい"), line("いいえ"), line("はい"))
    assert sources(memory.recent()) == ["はい", "いいえ", "はい"]


def test_symbols_only_text_is_not_a_beginning_of_another_line():
    memory = filled(line("……"), line("……そうか"))
    assert sources(memory.recent()) == ["……", "……そうか"]
    assert len(filled(line("……"), line("……")).recent()) == 1


def test_replacing_without_number_keeps_the_number():
    memory = filled(line("だけど", 7), line("だけど俺は"))
    assert memory.recent()[0].dialogue_id == 7


def test_keeps_a_fixed_number_and_clears():
    memory = filled(*(line(f"大{i}", i) for i in range(KEEP + 5)), size=20)
    assert sources(memory.recent(exclude_id=10)) == [f"大{i}" for i in range(5, 10)]  # 0 ~ 4 는 버려짐
    memory.clear()
    assert memory.recent() == []
