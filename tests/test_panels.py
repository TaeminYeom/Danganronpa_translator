"""정보 화면 판정 시험 (BR-U4-01, 02, 11 ~ 14, 17, 40, 50, NFR-U4-02)."""

from __future__ import annotations

import time
from dataclasses import replace

import numpy as np
import pytest

from screen_translator.recognition.panels import PanelDetector, PanelReader
from screen_translator.recognition.shape import PANEL, pack, unpack
from tests.panels import BLUE, GRAY, HELP, ITEMS, TOP, panel_screen
from tests.screens import _fill, screen

A, B, EMPTY = panel_screen("ITEM 1"), panel_screen("ITEM 7"), panel_screen()
ROOM = screen("HELLO", icon=True)


def test_every_mark_must_match_and_the_first_definition_wins():
    reader = PanelReader((HELP, ITEMS))
    assert reader.find(A) is HELP and reader.find(panel_screen(side=BLUE)) is ITEMS
    assert reader.find(ROOM) is None
    one = ROOM.copy()
    _fill(one, TOP, GRAY)
    assert reader.find(one) is None
    same = replace(ITEMS, marks=HELP.marks)
    assert PanelReader((same, HELP)).find(A) is same


@pytest.mark.parametrize("shift, found", [(16, True), (17, False), (-16, True), (-17, False)])
def test_color_tolerance(shift, found):
    image = A.copy()
    _fill(image, TOP, tuple(c + shift for c in GRAY))
    assert (PanelReader((HELP,)).find(image) is HELP) == found


@pytest.mark.parametrize("covered, found", [(0.05, True), (0.2, False)])
def test_part_of_the_mark_may_be_covered(covered, found):
    image = A.copy()
    _fill(image, replace(TOP, width=TOP.width * covered), (0, 0, 0))
    assert (PanelReader((HELP,)).find(image) is HELP) == found


def test_one_changed_character_is_another_text_but_noise_is_not():
    a, b = (PanelReader.shape(image, HELP) for image in (A, B))
    assert a.layout == f"{PANEL}도움말" and not a.same_text(b)
    assert np.count_nonzero(a.text != b.text) < 0.0008 * a.text.size  # 대사의 기준으로는 놓친다
    noisy = np.clip(A.astype(int) + np.random.default_rng(1).integers(-1, 2, A.shape), 0, 255).astype(np.uint8)
    assert a.same_dialogue(PanelReader.shape(noisy, HELP))
    assert not a.same_text(PanelReader.shape(A, replace(HELP, name="다른 화면")))
    assert np.array_equal(unpack(pack(a.text)), a.text)


def test_requested_once_after_the_text_stays_the_same():
    d = PanelDetector((HELP,))
    first = d.look(A, 1.0)
    assert d.look(A, 1.3) is first and d.due(1.3) is None
    assert d.due(1.5) is first and first.since == 1.0  # 새 화면이 오지 않아도 시간으로 판정
    assert d.due(9.0) is None
    d.look(B, 2.0)
    d.look(A, 2.2)  # 빨리 지나간 항목은 요청하지 않는다
    d.look(B, 2.4)
    assert d.due(2.8) is None and d.due(2.9).since == 2.4
    d.look(EMPTY, 3.0)
    assert d.due(9.0) is None  # 글자 없는 화면


def test_same_text_after_reopening_is_requested_only_if_something_else_was_translated():
    d = PanelDetector((HELP,))
    first = d.look(A, 1.0)
    d.due(2.0)
    assert d.look(ROOM, 3.0) is None and d.due(9.0) is None
    again = d.look(A, 4.0)
    assert d.due(5.0) is None and again.visit_id == first.visit_id < 0
    d.look(ROOM, 6.0)
    d.forget()  # 대사를 번역함
    later = d.look(A, 7.0)
    assert d.due(8.0) is later and later.visit_id != first.visit_id


def test_another_panel_gets_another_line():
    d = PanelDetector((HELP, ITEMS))
    ids = [d.look(image, n).visit_id for n, image in enumerate((A, B, panel_screen("X", side=BLUE), A))]
    assert ids[0] == ids[1] and len(set(ids)) == 3


def test_failed_text_is_requested_again_after_moving_away():
    d = PanelDetector((HELP,))
    panel = d.look(A, 1.0)
    d.due(2.0)
    d.mark_failed(99)
    d.mark_failed(panel.visit_id)
    d.look(A, 3.0)
    assert d.due(9.0) is None  # 그대로 있으면 되풀이하지 않는다
    d.look(ROOM, 10.0)
    d.look(A, 11.0)
    assert d.due(12.0) is not None
    d.reset()
    d.look(A, 13.0)
    assert d.due(14.0) is None  # 캡처를 다시 시작해도 마지막 요청은 기억함


def test_time_per_frame():
    d = PanelDetector((HELP, ITEMS, *(replace(ITEMS, name=str(n)) for n in range(8))))

    def fastest(image):
        spent = []
        for n in range(7):
            start = time.perf_counter()
            d.look(image, float(n))
            spent.append(time.perf_counter() - start)
        return min(spent)

    assert fastest(ROOM) < 0.010 and fastest(A) < 0.040
