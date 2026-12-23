"""대사 변화 판정 시험 (BR-U1-12, 15 ~ 22, 36, 62). 글자는 짧은 문자열로 흉내 낸다."""

from __future__ import annotations

import numpy as np
import pytest

from screen_translator.recognition.change_detector import ChangeDetector, ChangeState
from screen_translator.recognition.classifier import DIALOGUE, ScreenClassifier
from screen_translator.recognition.evidence import ScreenEvidence, TextSignature
from tests.screens import SPEC


def signature(text: str) -> TextSignature:
    """글자마다 200칸 중 자기 자리의 무늬를 채운다. 전체 100,000칸이라 글자 하나 ≈ 0.001."""
    mask = np.zeros(100_000, bool)
    for index, letter in enumerate(text):
        pattern = np.random.default_rng(ord(letter)).random(200) < 0.5
        mask[index * 200 : (index + 1) * 200] = pattern
    return TextSignature(mask)


class Player:
    """화면을 0.1초 간격으로 넣고, 요청이 나온 (대사 번호, 완료 시각, 화면 시각) 을 모은다."""

    def __init__(self):
        self.detector, self.now, self.requests = ChangeDetector(SPEC), 0.0, []

    def show(self, text, *, icon=False, auto=False, name_box=False, times=1):
        state = None
        for _ in range(times):
            evidence = ScreenEvidence(icon, auto, bool(text), signature(text), name_box)
            is_dialogue = ScreenClassifier().classify(evidence) == DIALOGUE
            state = self.detector.update(evidence, round(self.now, 1), is_dialogue=is_dialogue, allow_previous_frame=True)
            if state is ChangeState.STABLE:
                found = self.detector.current()
                self.requests.append((found.dialogue_id, found.completed_at, round(self.now, 1)))
            self.now += 0.1
        return state

    def type(self, text, **marks):
        """두 글자씩 나타난 뒤 아이콘이 뜨고 잠시 머문다."""
        for end in range(2, len(text), 2):
            self.show(text[:end], **{k: v for k, v in marks.items() if k == "auto"})
        self.show(text, icon=not marks, times=10, **marks)

    @property
    def ids(self):
        return [r[0] for r in self.requests]


@pytest.fixture
def player():
    return Player()


def test_requested_once_after_all_letters_appear(player):
    player.type("ABCDEFGH")
    # 화면: 0.0 AB, 0.1 ABCD, 0.2 ABCDEF, 0.3 전부 + 아이콘, 0.4 확인
    assert player.requests == [(1, 0.3, 0.4)]


def test_icon_after_the_text_counts_from_the_icon(player):
    player.show("ABCD", times=3)
    player.show("ABCD", icon=True, times=5)
    assert player.requests == [(1, 0.3, 0.3)]


def test_text_stable_when_icon_is_visible_in_only_the_previous_frame(player):
    player.show("ABCD", icon=True)
    assert player.requests == []
    player.show("ABCD")
    assert player.requests == [(1, 0.0, 0.1)]


def test_text_without_icon_can_complete_when_text_clears_and_name_box_stays(player):
    player.show("ABCD", name_box=True, times=2)
    assert player.requests == []
    assert player.show("", name_box=True) is ChangeState.STABLE_PREVIOUS
    assert player.detector.current() is None
    assert player.detector.last_completed().signature.difference(signature("ABCD")) == 0


def test_text_disappearing_with_name_box_cannot_complete_without_icon(player):
    player.show("ABCD", name_box=True, times=2)
    assert player.show("") is ChangeState.CHANGING


def test_single_text_frame_cannot_complete_when_name_box_stays(player):
    player.show("ABCD", name_box=True)
    assert player.show("", name_box=True) is ChangeState.CHANGING


def test_glyph_match_tolerates_outline_movement_but_requires_each_glyph():
    before = np.zeros((20, 35), dtype=bool)
    before[5:15, 5:8] = True
    shifted = np.roll(before, 1, axis=1)
    with_new_glyph = shifted.copy()
    with_new_glyph[5:15, 12:14] = True
    baseline = TextSignature(before)
    assert baseline.same_glyphs(TextSignature(shifted))
    assert not baseline.same_glyphs(TextSignature(with_new_glyph))


def test_old_icon_left_on_the_next_dialogue(player):
    player.type("ABCDEFGH")
    player.show("PQ", icon=True)  # 앞 대사의 아이콘이 남음
    player.show("PQRS", icon=True)
    player.show("PQRSTU")
    player.show("PQRSTUVW", icon=True, times=5)
    assert player.ids == [1, 2] and player.requests[1][1] == pytest.approx(1.6)


@pytest.mark.parametrize("icon_stays", [False, True])
def test_old_icon_cannot_complete_text_that_pauses_while_appearing(player, icon_stays):
    player.type("ABCDEFGH")
    player.show("PQ", icon=True)
    player.show("PQ", icon=icon_stays)
    assert player.ids == [1]

    player.show("PQRS")
    player.show("PQRSTUVW", icon=True, times=2)
    assert player.ids == [1, 2]


def test_no_mark_never_completes(player):
    player.show("ABCDEFGH", times=50)
    assert player.requests == []


def test_auto_mode_waits_until_text_is_stable(player):
    player.show("ABCD", auto=True, times=4)  # 나타나다가 0.4초 멈춤
    player.show("ABCDEFGH", auto=True, times=10)
    assert player.requests == [(1, 0.4, 0.9)]


def test_toggling_auto_does_not_request_again(player):
    player.type("ABCDEFGH")
    player.show("ABCDEFGH", auto=True, times=10)
    player.show("ABCDEFGH", icon=True, times=5)
    assert player.ids == [1]


def test_same_dialogue_after_a_menu_or_in_a_row(player):
    player.type("ABCDEFGH")
    player.show("", times=3)
    player.show("ABCDEFGH", icon=True, times=5)  # 메뉴를 닫음
    player.show("mnopqrst", times=5)  # 표시 없는 다른 화면의 글자
    player.type("ABCDEFGH")  # 같은 대사가 또 나타남
    assert player.ids == [1]
    assert player.detector.current().dialogue_id == 1


def test_same_text_after_another_dialogue_is_new(player):
    for text in ("ABCDEFGH", "PQRSTUVW", "ABCDEFGH"):
        player.type(text)
    assert len(set(player.ids)) == 3


def test_text_that_grows_after_completion_keeps_its_number(player):
    player.show("ABCD", icon=True, times=3)
    player.show("ABCDEFGH", icon=True, times=3)
    assert player.ids == [1]
    player.show("ABCDEFGH", icon=True, times=4)
    assert player.ids == [1, 1]


def test_failed_dialogue_is_requested_again_only_after_it_reappears(player):
    player.type("ABCDEFGH")
    player.detector.mark_failed(1)
    player.show("ABCDEFGH", icon=True, times=10)
    assert player.ids == [1]
    player.show("", times=2)
    player.show("ABCDEFGH", icon=True, times=10)
    assert player.ids == [1, 1]
    player.show("", times=2)
    player.show("ABCDEFGH", icon=True, times=5)
    assert player.ids == [1, 1]  # 다시 실패하지 않으면 더 요청하지 않음


def test_failure_reported_while_the_dialogue_is_hidden(player):
    player.type("ABCDEFGH")
    player.show("")
    player.detector.mark_failed(1)
    player.show("ABCDEFGH", icon=True, times=3)
    assert player.ids == [1, 1]


def test_failure_of_an_older_dialogue_is_ignored(player):
    player.type("ABCDEFGH")
    player.type("PQRSTUVW")
    player.detector.mark_failed(1)
    player.show("")
    player.show("PQRSTUVW", icon=True, times=5)
    assert len(player.ids) == 2


def test_manual_on_complete_dialogue_counts_as_handled(player):
    player.type("ABCDEFGH")
    player.detector.mark_failed(1)
    handled = player.detector.mark_handled()
    assert handled.complete and handled.dialogue_id == 1
    player.show("")
    player.show("ABCDEFGH", icon=True, times=5)
    assert player.ids == [1]


def test_manual_while_appearing_still_gets_the_final_request(player):
    player.show("ABCD")
    handled = player.detector.mark_handled()
    assert not handled.complete
    player.show("ABCDEFGH", icon=True, times=3)
    assert player.ids == [handled.dialogue_id]


def test_manual_right_after_closing_a_menu_uses_the_last_number(player):
    player.type("ABCDEFGH")
    player.show("")
    player.show("ABCDEFGH", icon=True)
    handled = player.detector.mark_handled()
    assert handled.dialogue_id == 1 and handled.complete
    player.show("ABCDEFGH", icon=True, times=5)
    assert player.ids == [1]


def test_manual_without_text_has_no_dialogue(player):
    assert player.detector.mark_handled() is None
    player.type("ABCDEFGH")
    player.show("")
    assert player.detector.mark_handled() is None


def test_reset_remembers_the_last_dialogue(player):
    player.type("ABCDEFGH")
    player.detector.reset()
    player.show("ABCDEFGH", icon=True, times=5)
    assert player.ids == [1]


def test_states(player):
    assert player.show("") is ChangeState.UNCHANGED
    assert player.show("AB") is ChangeState.CHANGING
    assert player.show("AB") is ChangeState.UNCHANGED
    assert player.show("") is ChangeState.CHANGING
