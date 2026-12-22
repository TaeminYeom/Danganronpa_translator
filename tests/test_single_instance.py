"""중복 실행 방지 시험 (BR-U1-08)."""

from __future__ import annotations

from screen_translator.single_instance import SingleInstance

NAME = "Local\\screen_translator_test"


def test_second_instance_is_refused_until_first_ends():
    first, second = SingleInstance(NAME), SingleInstance(NAME)
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()
