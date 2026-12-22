"""번역 1건의 처리: 캐시 → 요청 → 재번역 루프 → 결과 처리 (U3 흐름 2 ~ 5). 표시 · 저장 · 스레드는 모른다."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field, replace
from datetime import datetime
from itertools import count
from typing import Callable

import numpy as np
from PIL import Image

from screen_translator.config.models import PanelSpec
from screen_translator.config.runtime import RuntimeConfig
from screen_translator.glossary.text import compact
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.image_ops import PreparedImage
from screen_translator.handlers.panel import PanelHandler, UnknownHandler
from screen_translator.handlers.parsing import ParseError, TranslationResult
from screen_translator.handlers.prompt import text_was_dropped
from screen_translator.handlers.registry import HandlerRegistry, ScreenHandler
from screen_translator.pipeline.jobs import ErrorKind, OutcomeKind, TranslationJob, TranslationOutcome, Trigger
from screen_translator.pipeline.last_dialogue import LastDialogue
from screen_translator.pipeline.result_processor import ResultProcessor
from screen_translator.recognition.classifier import DIALOGUE
from screen_translator.recognition.panels import PanelReader
from screen_translator.recognition.shape import PANEL, DialogueShape, ShapeReader
from screen_translator.review.prompts import fit_reword_task, fix_task, improve_task
from screen_translator.review.reviewer import check_rules, review
from screen_translator.storage.records import CacheEntry, basis_of
from screen_translator.storage.store import TranslationStore
from screen_translator.translation.context import ContextEntry, ContextMemory
from screen_translator.translation.model_client import (
    ChatMessage,
    GenerationOptions,
    ModelClient,
    ModelError,
    ModelGenerationError,
    ModelHTTPError,
    ModelTimeout,
)

log = logging.getLogger(__name__)

REWORD_TEMPERATURE = 0.8  # 수동 재번역의 두 번째부터 (BR-U3-103)


def server_error(exc: Exception, limit_s: float) -> tuple[ErrorKind, str]:
    """서버 오류의 종류와 화면에 보일 값."""
    if isinstance(exc, ModelTimeout):
        return ErrorKind.TIMEOUT, f"{limit_s:g}"
    if isinstance(exc, ModelHTTPError):
        return ErrorKind.HTTP, str(exc.status_code)
    return ErrorKind.UNAVAILABLE, ""


class RequestSetup:
    """설정 묶음 1개로 요청을 만드는 데 필요한 것. 설정이 바뀌면 새로 만든다."""

    def __init__(self, config: RuntimeConfig) -> None:
        profile = config.profile
        self.config = config
        dialogue = DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction)
        self.registry = HandlerRegistry()
        self.registry.register(dialogue)
        self.registry.register(UnknownHandler(dialogue))
        conditions = (profile.translate_region, profile.scale, dialogue.instruction)
        self.request_id = hashlib.sha256(repr(conditions).encode()).hexdigest()[:16]
        screen = profile.dialogue_screen
        self._shapes = ShapeReader(screen) if screen.can_compare_speaker else None
        self._panels: dict[str, PanelSpec] = {}
        self._panel_ids: dict[str, str] = {}
        for spec in profile.panels:
            handler, key = PanelHandler(dialogue, spec), f"{PANEL}{spec.name}"
            self.registry.register(handler, key)
            self._panels[key] = spec
            # 화면 정의를 고치면 그 화면만 새로 번역한다 (PU4-C2)
            values = (self.request_id, handler.region, handler.scale, handler.task)
            self._panel_ids[key] = hashlib.sha256(repr(values).encode()).hexdigest()[:16]

    def request_id_of(self, shape: DialogueShape) -> str:
        """이 모양의 화면을 번역하는 조건. 대사의 값은 U3 과 같다."""
        return self._panel_ids.get(shape.layout, self.request_id)

    def shape(self, image: np.ndarray) -> DialogueShape | None:
        """대사 모양. 이름 위치가 프로필에 없거나 글자가 없으면 None (캐시를 쓰지 않음)."""
        shape = self._shapes.read(image) if self._shapes else None
        return shape if shape is not None and shape.text_pixels else None

    def shape_of(self, job: TranslationJob) -> DialogueShape | None:
        """캐시에서 찾을 모양. 모르는 화면과 나타나는 중인 대사는 None."""
        if job.panel:
            spec = self._panels.get(job.handler_key)
            shape = PanelReader.shape(job.frame.image, spec) if spec else None
            return shape if shape is not None and shape.text_pixels else None
        return self.shape(job.frame.image) if job.on_dialogue and not job.partial else None

    def warm_up_messages(self) -> list[ChatMessage]:
        """모델 준비 요청. 지시문 · 용어집 · 이미지 크기는 실제 번역과 같게 한다 (BR-U3-30)."""
        handler = self.registry.get(DIALOGUE)
        blank = Image.new("RGB", self.config.profile.capture_target.base_size)
        return handler.build_messages(handler.crop(blank), self.config.glossary)


@dataclass(frozen=True, eq=False)
class JobResult:
    outcome: TranslationOutcome
    cache: CacheEntry | None = None  # 저장할 캐시
    last: LastDialogue | None = None  # 새 수동 재번역 대상. None = 바꾸지 않음


class _Failed(Exception):
    """이 작업의 요청이 실패함."""

    def __init__(self, kind: ErrorKind, detail: str = "") -> None:
        super().__init__(kind.value)
        self.kind = kind
        self.detail = detail


@dataclass(eq=False)
class _Work:
    """작업 1건을 하는 동안의 상태."""

    job: TranslationJob
    setup: RequestSetup
    handler: ScreenHandler
    prepared: PreparedImage
    options: GenerationOptions
    context: tuple[ContextEntry, ...] = ()
    retried: bool = False  # 형식 오류의 재요청을 이미 씀. 작업 1건에 1회 (BR-U3-69)
    text_dropped: bool = False
    server_failed: bool = False
    retry_count: int = 0
    reasons: list[str] = field(default_factory=list)


class JobTranslator:
    """번역 스레드에서만 쓴다."""

    def __init__(
        self,
        client: ModelClient,
        store: TranslationStore,
        context: ContextMemory,
        *,
        on_request: Callable[[], None] = lambda: None,
        is_closed: Callable[[], bool] = lambda: False,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        """on_request: 모델에 보내기 직전에 부름 ("번역 중" 표시). is_closed: 종료하느라 끊은 요청은 기록하지 않게."""
        self._client = client
        self._store = store
        self._context = context
        self._processor = ResultProcessor(context)
        self._on_request = on_request
        self._is_closed = is_closed
        self._now = now
        self._line_ids = count(1)

    def translate(self, job: TranslationJob, setup: RequestSetup) -> JobResult:
        """elapsed_s · waited_recovery 는 부르는 쪽이 채운다."""
        work: _Work | None = None
        try:
            if job.trigger is not Trigger.IMPROVE:
                is_dialogue = job.screen_type == DIALOGUE
                context = tuple(self._context.recent(job.dialogue_id)) if is_dialogue else ()
                shape = setup.shape_of(job)
                if job.trigger is Trigger.AUTO and (hit := self._cached(shape, setup)):
                    return self._finish(job, setup, hit, context=context, shape=shape, from_cache=True)
            handler = setup.registry.get(job.handler_key)
            options = setup.config.options if handler.screen_type == DIALOGUE else setup.config.panel_options
            work = _Work(job, setup, handler, handler.crop(Image.fromarray(job.frame.image)), options)
            self._on_request()
            if job.trigger is Trigger.IMPROVE:
                return self._improve(work)
            work.context = context
            result = self._request(work, allow_empty=True)
            if result.is_empty:
                return JobResult(self._outcome(job, OutcomeKind.EMPTY, work, result=result))
            result = self._review_loop(work, result)
            return self._finish(job, setup, result, work, context=context, shape=shape)
        except _Failed as exc:
            return JobResult(
                self._outcome(job, OutcomeKind.FAILED, work, error_kind=exc.kind, error_detail=exc.detail)
            )
        except Exception as exc:
            log.exception("작업 %d 의 예상하지 못한 오류", job.job_no)
            values = {"error_kind": ErrorKind.INTERNAL, "error_detail": type(exc).__name__}
            return JobResult(self._outcome(job, OutcomeKind.FAILED, work, **values))

    @staticmethod
    def _outcome(job: TranslationJob, kind: OutcomeKind, work: _Work | None, **values) -> TranslationOutcome:
        if work is not None:
            values = {
                "retried": work.retried, "text_dropped": work.text_dropped, "server_failed": work.server_failed,
                "retry_count": work.retry_count, "reasons": tuple(work.reasons),
            } | values  # fmt: skip
        return TranslationOutcome(job, kind, 0.0, **values)

    # ---------------------------------------------------------------- 캐시

    def _cached(self, shape: DialogueShape | None, setup: RequestSetup) -> TranslationResult | None:
        """지금 조건으로도 쓸 수 있는 저장된 번역 (흐름 3)."""
        if shape is None:
            return None
        found = self._store.find(setup.config.profile_id, shape)
        if len(found) != 1:  # 둘 이상이면 어느 것인지 알 수 없다 (BR-U3-13)
            return None
        return found[0].result if self._basis(found[0].result, setup, shape) == found[0].basis else None

    @staticmethod
    def _basis(result: TranslationResult, setup: RequestSetup, shape: DialogueShape):
        config = setup.config
        return basis_of(result, config.glossary, config.settings.server.model, setup.request_id_of(shape))

    # ---------------------------------------------------------------- 요청

    def _send(self, work: _Work, task: str, context: tuple[ContextEntry, ...], options: GenerationOptions) -> str:
        config = work.setup.config
        messages = work.handler.build_messages(work.prepared, config.glossary, context, task=task)
        response = self._client.chat(messages, options, timeout_s=config.settings.server.timeout_s)
        work.text_dropped |= text_was_dropped(messages[0].text, response.input_tokens)
        return response.text

    def _request(
        self, work: _Work, task: str = "", options: GenerationOptions | None = None, *, allow_empty: bool = False
    ) -> TranslationResult:
        """번역 요청. 형식 오류와 생성 중단은 작업 1건에 한 번만 다시 요청한다 (BR-U1-42, BR-U3-69)."""
        while True:
            text: str | None = None
            try:
                text = self._send(work, task, work.context, options or work.options)
                return work.handler.parse(text, allow_empty=allow_empty)
            except (ParseError, ModelGenerationError) as exc:
                kind = ErrorKind.FORMAT if isinstance(exc, ParseError) else ErrorKind.GENERATION
                self._log_error(work, kind, exc, text, final=work.retried)
                if work.retried:
                    raise _Failed(kind) from exc
                work.retried = True
            except ModelError as exc:
                kind, detail = server_error(exc, work.setup.config.settings.server.timeout_s)
                self._log_error(work, kind, exc, None, final=True)
                raise _Failed(kind, detail) from exc

    def _log_error(self, work: _Work, kind: ErrorKind, exc: Exception, response: str | None, *, final: bool) -> None:
        if self._is_closed():
            return
        log.warning(
            "번역 오류 %s: %s | %s 작업 %d | 재요청 뒤 %s | 최종 실패 %s | 응답 %r",
            kind.value, exc, work.job.trigger.value, work.job.job_no,
            "예" if work.retried else "아니오", "예" if final else "아니오", response,
            extra={"repeat_key": f"server {kind.value}"} if kind.is_server else None,
        )  # fmt: skip

    # --------------------------------------------------------- 재번역 루프

    def _review_loop(self, work: _Work, result: TranslationResult) -> TranslationResult:
        """평가에 걸리면 이유를 넣어 다시 번역한다. 마지막 번역은 평가하지 않는다 (흐름 4)."""
        config = work.setup.config
        settings = config.settings.review
        if not settings.enabled or work.job.partial:
            return result

        def ask(task: str) -> str:
            return self._send(work, task, (), work.options)

        while work.retry_count < settings.max_retries:
            verdict = review(result, config.glossary, ask)
            work.server_failed |= verdict.server_failed
            if verdict.passed:
                break
            work.reasons += verdict.reasons
            try:
                result = self._request(work, fix_task(result.translation, verdict.reasons))
            except _Failed as exc:  # 이전 번역을 쓴다 (BR-U3-66)
                work.server_failed |= exc.kind.is_server
                break
            work.retry_count += 1
        return result

    # --------------------------------------------------------- 수동 재번역

    def _improve(self, work: _Work) -> JobResult:
        """최근 대사를 고쳐서 다시 번역한다 (BR-U3-100 ~ 109)."""
        target, config = work.job.target, work.setup.config
        assert target is not None
        work.context = target.context
        reasons = check_rules(target.result, config.glossary)
        work.reasons += reasons
        options = work.options
        if target.presses == 0:
            task = improve_task(target.result.translation, reasons)
        else:
            task = fit_reword_task(target.translations, reasons, work.handler.prefix(config.glossary))
            if options.temperature is not None:
                options = replace(options, temperature=REWORD_TEMPERATURE)
        result = self._request(work, task, options)

        unchanged = compact(result.translation) == compact(target.result.translation)
        processed = self._processor.process(result, config.glossary, seen_at=self._now(), partial=True)
        if target.in_context and not unchanged:
            shown = processed.result
            speaker = shown.speaker_translation or shown.speaker_source
            self._context.update(ContextEntry(speaker, shown.source, shown.translation, target.dialogue_id))
        outcome = self._outcome(
            work.job, OutcomeKind.OK, work,
            result=processed.result, mismatches=processed.mismatches, line_id=target.line_id, unchanged=unchanged,
        )  # fmt: skip
        last = replace(
            target,
            result=target.result if unchanged else result,
            presses=target.presses + 1,
            translations=target.translations if unchanged else (*target.translations, result.translation),
        )
        store = target.shape is not None and not unchanged and not work.text_dropped
        cache = CacheEntry(target.shape, result, self._basis(result, work.setup, target.shape)) if store else None
        return JobResult(outcome, cache, last)

    # ------------------------------------------------------------ 결과 처리

    def _finish(
        self,
        job: TranslationJob,
        setup: RequestSetup,
        result: TranslationResult,
        work: _Work | None = None,
        *,
        context: tuple[ContextEntry, ...],
        shape: DialogueShape | None,
        from_cache: bool = False,
    ) -> JobResult:
        """화자 표기 · 불일치 · 후보 · 문맥 (U2 흐름 3) 과, 캐시 · 수동 재번역 대상 만들기."""
        kept = job.on_dialogue and not job.partial  # 문맥 · 캐시 · 후보에 넣는 대사 (BR-U3-26, 32)
        processed = self._processor.process(
            result, setup.config.glossary, seen_at=self._now(), dialogue_id=job.dialogue_id, partial=not kept
        )
        line_id = next(self._line_ids)
        outcome = self._outcome(
            job, OutcomeKind.OK, work,
            result=processed.result, mismatches=processed.mismatches, candidates=processed.candidates,
            line_id=line_id, from_cache=from_cache,
        )  # fmt: skip
        dropped = work is not None and work.text_dropped  # 용어집 없이 번역된 것은 저장하지 않는다 (BR-U3-33)
        last = LastDialogue(
            line_id=line_id,
            frame=job.frame,
            result=result,
            screen_type=job.screen_type,
            panel=job.panel,
            dialogue_id=job.dialogue_id,
            partial=job.partial,
            translations=(result.translation,),
            context=context,
            shape=shape,  # 대사 화면이 아니거나 나타나는 중이면 None
            in_context=kept and job.dialogue_id is not None,
        )
        store = shape is not None and not from_cache and not dropped
        cache = CacheEntry(shape, result, self._basis(result, setup, shape)) if store else None
        return JobResult(outcome, cache, last)
