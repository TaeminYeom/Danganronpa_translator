"""C03 ChangeDetector: 새 대사인지, 대사가 다 나타났는지 판정한다 (BR-U1-12, 15 ~ 22, 36, 62).

캡처 스레드만 부른다. 새 화면마다 `update` 를 한 번 부른다.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from itertools import count

from screen_translator.config.models import DialogueScreenSpec
from screen_translator.recognition.evidence import ScreenEvidence, TextSignature

NAME_BOX_FADE_DROP = 0.10


class ChangeState(Enum):
    UNCHANGED = "unchanged"
    CHANGING = "changing"
    STABLE = "stable"  # 다 나타났고 번역을 요청해야 함
    STABLE_PREVIOUS = "stable_previous"  # 글자가 사라져서 바로 앞 화면의 번역을 요청


@dataclass(eq=False)
class Dialogue:
    dialogue_id: int
    signature: TextSignature
    appeared_at: float
    completed_at: float | None = None  # None = 나타나는 중
    needs_retry: bool = False  # 번역에 실패했거나 대기 중에 버려짐
    left_screen: bool = False  # needs_retry 가 된 뒤 화면에서 사라진 적이 있음

    @property
    def complete(self) -> bool:
        return self.completed_at is not None


class ChangeDetector:
    def __init__(self, spec: DialogueScreenSpec) -> None:
        self._spec = spec
        self._ids = count(1)
        self._previous: ScreenEvidence | None = None
        self._previous_icon_trusted = False
        self._unmarked_stable = False
        self._text_since = 0.0  # 지금 글자가 처음 보인 시각
        self._icon_since = 0.0  # 지금 글자와 아이콘이 함께 처음 보인 시각
        self._current: Dialogue | None = None
        self._last: Dialogue | None = None  # 마지막으로 다 나타난 대사

    def current(self) -> Dialogue | None:
        return self._current

    def last_completed(self) -> Dialogue | None:
        return self._last

    def reset(self) -> None:
        """게임 창을 다시 찾음. 마지막 대사는 기억한다 (BR-U1-62)."""
        self._previous = None
        self._previous_icon_trusted = False
        self._unmarked_stable = False
        self._leave()

    # ------------------------------------------------------------- 화면 1장

    def update(
        self, evidence: ScreenEvidence, captured_at: float, *, is_dialogue: bool, allow_previous_frame: bool = False
    ) -> ChangeState:
        previous, self._previous = self._previous, evidence
        previous_icon_trusted, self._previous_icon_trusted = self._previous_icon_trusted, False
        unmarked_stable, self._unmarked_stable = self._unmarked_stable, False
        if allow_previous_frame and unmarked_stable and previous is not None and evidence.name_box_visible:
            if not evidence.text_present or self._fade_started(previous, evidence):
                if self._complete(previous, self._text_since) is ChangeState.STABLE:
                    self._leave()
                    return ChangeState.STABLE_PREVIOUS
        if not evidence.text_present:
            changed = self._current is not None
            self._leave()
            return ChangeState.CHANGING if changed else ChangeState.UNCHANGED

        if self._current is None or previous is None or not self._same_text(previous, evidence):
            # 글자가 바뀌는 동안 계속 보인 아이콘은 앞 대사에 속한다.
            self._previous_icon_trusted = (
                is_dialogue and evidence.icon_visible and (previous is None or not previous.icon_visible)
            )
            self._text_changed(previous, evidence, captured_at)
            return ChangeState.CHANGING

        new_icon = evidence.icon_visible and not previous.icon_visible
        self._previous_icon_trusted = is_dialogue and evidence.icon_visible and (new_icon or previous_icon_trusted)
        has_icon = self._previous_icon_trusted or (allow_previous_frame and previous_icon_trusted)
        if new_icon:
            self._icon_since = captured_at
        if self._current.complete:
            return ChangeState.UNCHANGED
        if has_icon and (is_dialogue or allow_previous_frame):
            return self._complete(evidence, self._icon_since)
        if is_dialogue and (evidence.auto_visible or evidence.icon_visible):
            if captured_at - self._text_since >= self._spec.stable_s:
                return self._complete(evidence, self._text_since)
        self._unmarked_stable = (
            allow_previous_frame and evidence.name_box_visible and (previous.name_box_visible or previous.icon_visible)
            and not previous.auto_visible and not evidence.auto_visible and not evidence.icon_visible
        )
        return ChangeState.UNCHANGED

    @staticmethod
    def _fade_started(previous: ScreenEvidence, now: ScreenEvidence) -> bool:
        return (
            previous.name_box_vivid_ratio - now.name_box_vivid_ratio >= NAME_BOX_FADE_DROP
            and previous.signature.lost_in(now.signature) >= 0.8
        )

    def _text_changed(self, previous: ScreenEvidence | None, now: ScreenEvidence, captured_at: float) -> None:
        self._text_since = self._icon_since = captured_at
        current = self._current
        if current is not None and previous is not None:
            if previous.signature.lost_in(now.signature) < self._spec.new_dialogue_min_lost:
                current.completed_at = None  # 앞 글자가 남은 채 늘어남: 같은 대사가 나타나는 중
                return
            self._leave()
        self._current = Dialogue(next(self._ids), now.signature, captured_at)

    def _complete(self, evidence: ScreenEvidence, completed_at: float) -> ChangeState:
        current, last = self._current, self._last
        assert current is not None
        if last is not None and self._matches_last(last.signature, evidence.signature):
            last.completed_at = completed_at
            self._current = last  # 같은 대사: 번호를 되돌림 (BR-U1-20)
            if not (last.needs_retry and last.left_screen):
                return ChangeState.UNCHANGED
        else:
            current.completed_at = completed_at
            current.signature = evidence.signature
            self._last = current
        self._requested(self._last)
        return ChangeState.STABLE

    def judge_once(self, evidence: ScreenEvidence, captured_at: float, *, is_dialogue: bool) -> None:
        """화면을 계속 보지 않을 때 (자동 번역 꺼짐) 1장만으로 판정한다.

        이어지는 화면을 볼 수 없으므로 대사 화면이면 다 나타난 것으로 본다 (BR-U3-32).
        """
        self.update(evidence, captured_at, is_dialogue=False)
        if is_dialogue and self._current is not None and not self._current.complete:
            self._complete(evidence, captured_at)

    # ---------------------------------------------------------- 번역 쪽 소식

    def mark_handled(self) -> Dialogue | None:
        """지금 화면을 수동으로 번역함. 다 나타난 대사면 자동으로 다시 요청하지 않는다 (BR-U1-36).

        돌려주는 값: 지금 대사. 글자가 없으면 None.
        """
        last, now = self._last, self._previous
        if self._current is None or now is None:
            return None
        if last is not None and not self._current.complete and self._matches_last(last.signature, now.signature):
            # 메뉴를 닫은 직후처럼 마지막 대사가 다시 나타났고 아직 확인 전
            last.completed_at = self._text_since
            self._current = last
        if self._current.complete:
            self._requested(self._current)
        return self._current

    def mark_failed(self, dialogue_id: int) -> None:
        """번역에 실패했거나 대기 중에 버려짐. 사라졌다가 다시 나타나면 다시 요청한다 (BR-U1-21)."""
        last = self._last
        if last is not None and last.dialogue_id == dialogue_id:
            last.needs_retry = True
            last.left_screen = self._current is not last

    # ------------------------------------------------------------------

    def _same(self, a: TextSignature, b: TextSignature) -> bool:
        return a.difference(b) <= self._spec.same_text_max_diff

    def _same_text(self, previous: ScreenEvidence, now: ScreenEvidence) -> bool:
        return self._same(previous.signature, now.signature) or (
            previous.name_box_visible and now.name_box_visible and previous.signature.same_glyphs(now.signature)
        )

    def _matches_last(self, a: TextSignature, b: TextSignature) -> bool:
        return self._same(a, b) or a.same_glyphs(b)

    def _leave(self) -> None:
        if self._current is not None and self._current is self._last:
            self._last.left_screen = True
        self._current = None

    @staticmethod
    def _requested(dialogue: Dialogue) -> None:
        dialogue.needs_retry = False
        dialogue.left_screen = False
