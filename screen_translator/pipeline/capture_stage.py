"""캡처 스레드가 하는 일: 새 화면 판정 → 자동 번역 요청, 수동 번역 · 재번역 요청, 켜기 · 끄기 (흐름 2 · 3, U3 흐름 5).

`step()` 은 스레드 없이 한 번씩 부를 수 있다 (PU1-T1). 재생 시험은 `process_frame()` 을 그대로 쓴다 (PU1-T3). 녹화 도구는 `observers` 로 화면과 단축키를 함께 받는다.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from itertools import count
from typing import Callable, Protocol

from screen_translator.capture.source import Frame, FrameSource
from screen_translator.config.models import DialogueScreenSpec, PanelSpec
from screen_translator.pipeline.jobs import TranslationJob, Trigger
from screen_translator.pipeline.last_dialogue import LastDialogue
from screen_translator.pipeline.slots import JobSlots
from screen_translator.recognition.change_detector import ChangeDetector, ChangeState
from screen_translator.recognition.classifier import DIALOGUE, UNKNOWN, ScreenClassifier
from screen_translator.recognition.evidence import ScreenEvidence, ScreenEvidenceReader
from screen_translator.recognition.panels import Panel, PanelDetector

log = logging.getLogger(__name__)

WAIT_S = 0.1


class CaptureObserver(Protocol):
    def on_frame(self, frame: Frame) -> None: ...

    def on_hotkey(self, pressed_at: float) -> None: ...


class CaptureStage:
    def __init__(
        self,
        source: FrameSource,
        slots: JobSlots,
        *,
        spec: DialogueScreenSpec | None = None,
        panels: tuple[PanelSpec, ...] = (),
        auto: bool = False,
        observers: tuple[CaptureObserver, ...] = (),
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """spec: 대사 화면 판정 값. None 이면 판정하지 않는다 (대사 번호 없음). panels: 정보 화면의 정의. auto: 자동 번역을 켜고 시작."""
        self._source = source
        self._slots = slots
        self._observers = observers
        self._clock = clock
        self._requests: queue.SimpleQueue[tuple[float, LastDialogue | None]] = queue.SimpleQueue()
        self._changes: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._failures: queue.SimpleQueue[int] = queue.SimpleQueue()
        self._auto = auto
        self._set_spec(spec)
        self._panels = PanelDetector(panels)
        self._classifier = ScreenClassifier()
        self._job_numbers = count(1)
        self._last_no = 0

    # ---------------------------------------------------- 다른 스레드에서 부름

    def request_manual(self, pressed_at: float) -> None:
        """지금 화면을 번역한다."""
        self._requests.put((pressed_at, None))
        self._source.wake()

    def request_improve(self, pressed_at: float, target: LastDialogue | None) -> None:
        """target 을 고쳐서 다시 번역한다. 없으면 지금 화면을 번역한다 (BR-U3-106)."""
        self._requests.put((pressed_at, target))
        self._source.wake()

    def set_auto(self, enabled: bool) -> None:
        """자동 번역을 켜거나 끈다. 캡처 스레드가 다음 화면을 보기 전에 바꾼다 (PU3-P5)."""
        self._changes.put(lambda: self._switch_auto(enabled))
        self._source.wake()

    def configure(
        self,
        *,
        spec: DialogueScreenSpec | None = None,
        panels: tuple[PanelSpec, ...] | None = None,
        recapture: Callable[[], None] | None = None,
    ) -> None:
        """바뀐 것만 넣는다. spec: 새 판정 값, recapture: 캡처를 다시 시작하는 함수 (캡처 스레드에서 부름)."""

        def change() -> None:
            if spec is not None:
                self._set_spec(spec)
            if panels is not None:
                self._panels = PanelDetector(panels)
            if recapture is not None:
                recapture()
                self.reset_detection()

        self._changes.put(change)
        self._source.wake()

    def notify_failed(self, dialogue_id: int) -> None:
        """번역에 실패한 대사 · 정보 화면의 번호. 사라졌다가 다시 나타나면 한 번 더 요청한다 (BR-U1-21)."""
        self._failures.put(dialogue_id)

    # ------------------------------------------------------------ 캡처 스레드

    def run(self, stop: threading.Event) -> None:
        try:
            while not stop.is_set():
                try:
                    self.step(WAIT_S)
                except Exception:
                    log.exception("캡처 스레드 오류", extra={"repeat_key": "capture"})
                    stop.wait(WAIT_S)
        finally:
            self._source.stop()

    def step(self, timeout_s: float) -> None:
        self._apply_changes()
        self._source.tick()
        frame = self._source.wait_new(self._last_no, timeout_s)
        self._apply_changes()
        if frame is not None:
            self._new_frame(frame)
        else:
            self._still()
        while True:
            try:
                pressed_at, target = self._requests.get_nowait()
            except queue.Empty:
                return
            if target is None:
                self._translate_now(pressed_at)
            else:
                self._improve(pressed_at, target)

    def _apply_changes(self) -> None:
        while True:
            try:
                change = self._changes.get_nowait()
            except queue.Empty:
                return
            change()

    def _set_spec(self, spec: DialogueScreenSpec | None) -> None:
        """판정을 새로 시작한다. 마지막 대사는 기억하지 않는다 (BR-U3-75)."""
        self._reader = ScreenEvidenceReader(spec) if spec else None
        self._detector = ChangeDetector(spec) if spec else None
        self._previous_dialogue_frame: Frame | None = None

    def _switch_auto(self, enabled: bool) -> None:
        if enabled == self._auto:
            return
        self._auto = enabled
        if not enabled:
            dropped = self._slots.drop_auto()
            if dropped is not None and dropped.dialogue_id is not None:
                self._mark_failed(dropped.dialogue_id)  # 번역하지 못한 대사: 켜면 다시 요청
        # 떠 있는 대사부터 판정한다. 마지막으로 번역한 대사는 기억한다 (BR-U3-04)
        self.reset_detection()
        frame = self._source.latest()
        if enabled and frame is not None and frame.no == self._last_no:
            self._judge(frame)

    def process_frame(self, frame: Frame) -> None:
        """새 화면 1장을 처리한다. 같은 화면이 두 번 오지 않는다 (PU1-P2)."""
        for observer in self._observers:
            observer.on_frame(frame)
        if self._auto:  # 꺼져 있으면 화면을 판정하지 않는다 (BR-U3-03)
            self._judge(frame)

    def _read(self, frame: Frame) -> tuple[ScreenEvidence, bool]:
        assert self._reader is not None
        evidence = self._reader.read(frame.image)
        return evidence, self._classifier.classify(evidence) == DIALOGUE

    def _judge(self, frame: Frame) -> None:
        self._apply_failures()
        panel = self._panels.look(frame.image, frame.captured_at)
        if self._detector is not None:
            self._judge_dialogue(frame, on_panel=panel is not None)
        self._request_panel(frame, frame.captured_at)

    def _still(self) -> None:
        """새 화면이 없음. 멈춰 있는 메뉴도 시간이 지나면 번역한다 (BR-U4-17, PU4-P3)."""
        frame = self._source.latest() if self._auto else None
        if frame is not None and frame.no == self._last_no:
            self._apply_failures()
            self._request_panel(frame, self._clock())

    def _request_panel(self, frame: Frame, now: float) -> None:
        panel = self._panels.due(now)
        if panel is not None:
            self._put(self._panel_job(Trigger.AUTO, frame, panel.since, panel))

    def _panel_job(self, trigger: Trigger, frame: Frame, started_at: float, panel: Panel) -> TranslationJob:
        return TranslationJob(
            next(self._job_numbers),
            trigger,
            frame,
            started_at,
            dialogue_id=panel.visit_id,
            screen_type=panel.spec.type,
            on_dialogue=False,
            panel=panel.spec.name,
        )

    def _judge_dialogue(self, frame: Frame, *, on_panel: bool) -> None:
        """정보 화면 위에서도 계속 넣는다. 닫고 같은 대사로 돌아온 것을 알아야 한다 (BR-U4-03, 16)."""
        assert self._detector is not None
        evidence, is_dialogue = self._read(frame)
        previous, self._previous_dialogue_frame = self._previous_dialogue_frame, frame
        state = self._detector.update(
            evidence, frame.captured_at, is_dialogue=is_dialogue and not on_panel, allow_previous_frame=not on_panel
        )
        if state in (ChangeState.STABLE, ChangeState.STABLE_PREVIOUS):
            requested = previous if state is ChangeState.STABLE_PREVIOUS else frame
            dialogue = self._detector.last_completed()
            assert requested is not None and dialogue is not None and dialogue.completed_at is not None
            self._put(
                TranslationJob(
                    next(self._job_numbers), Trigger.AUTO, requested, dialogue.completed_at, dialogue.dialogue_id
                )
            )

    def reset_detection(self) -> None:
        """캡처를 새로 시작함 (게임 창을 다시 찾음, 끊김). 마지막 대사는 기억한다 (BR-U1-62)."""
        if self._detector is not None:
            self._detector.reset()
        self._previous_dialogue_frame = None
        self._panels.reset()

    def _new_frame(self, frame: Frame) -> None:
        self._last_no = frame.no
        self.process_frame(frame)

    def _apply_failures(self) -> None:
        while True:
            try:
                self._mark_failed(self._failures.get_nowait())
            except queue.Empty:
                return

    def _mark_failed(self, dialogue_id: int) -> None:
        if dialogue_id < 0:
            self._panels.mark_failed(dialogue_id)
        elif self._detector is not None:
            self._detector.mark_failed(dialogue_id)

    def _put(self, job: TranslationJob) -> None:
        for dropped in self._slots.put(job):
            # 밀려난 대사가 마지막 대사면 다시 나타날 때 요청한다 (BR-U1-21)
            if dropped.partial or dropped.dialogue_id is None or dropped.dialogue_id == job.dialogue_id:
                continue
            self._mark_failed(dropped.dialogue_id)
        if job.trigger is not Trigger.IMPROVE and not job.panel:
            self._panels.forget()

    def _translate_now(self, pressed_at: float) -> None:
        for observer in self._observers:
            observer.on_hotkey(pressed_at)
        frame = self._source.latest()
        if frame is None:
            log.info("게임 화면이 없어 단축키를 무시함")  # 상태 줄에 이유가 이미 보임 (BR-U1-63)
            return
        if frame.no != self._last_no:
            self._new_frame(frame)  # 번역할 화면과 판정한 화면을 같게 한다
        self._apply_failures()
        panel = self._panels.look(frame.image, frame.captured_at)
        if panel is not None:
            self._panels.requested(panel)
            self._put(self._panel_job(Trigger.MANUAL, frame, pressed_at, panel))
            return
        dialogue, screen_type = None, DIALOGUE
        if self._detector is not None and self._reader is not None:
            evidence, is_dialogue = self._read(frame)
            if not self._auto:
                self._detector.judge_once(evidence, frame.captured_at, is_dialogue=is_dialogue)
            dialogue = self._detector.mark_handled()
            known = is_dialogue or (dialogue is not None and dialogue.complete)
            if not known and not self._reader.name_box_visible(frame.image):
                screen_type = UNKNOWN  # 화면 전체를 보내 모델이 종류를 가린다 (BR-U4-23)
        self._put(
            TranslationJob(
                next(self._job_numbers),
                Trigger.MANUAL,
                frame,
                pressed_at,
                dialogue_id=dialogue.dialogue_id if dialogue else None,
                partial=dialogue is not None and not dialogue.complete,
                screen_type=screen_type,
                on_dialogue=dialogue is not None and dialogue.complete,
            )
        )

    def _improve(self, pressed_at: float, target: LastDialogue) -> None:
        for observer in self._observers:
            observer.on_hotkey(pressed_at)
        self._put(
            TranslationJob(
                next(self._job_numbers),
                Trigger.IMPROVE,
                target.frame,
                pressed_at,
                dialogue_id=target.dialogue_id,
                partial=target.partial,
                screen_type=target.screen_type,
                panel=target.panel,
                target=target,
            )
        )
