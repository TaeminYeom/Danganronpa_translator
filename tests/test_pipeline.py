"""전체 흐름과 정지 시험 (AC-03-2, AC-13-1, PU1-R7). 실제 스레드, 가짜 캡처 · 서버."""

from __future__ import annotations

import base64
import io
import time

import numpy as np
from PIL import Image

from screen_translator.display.messages import DisplayQueue
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.image_ops import RegionSpec
from screen_translator.handlers.registry import HandlerRegistry
from screen_translator.pipeline.capture_stage import CaptureStage
from screen_translator.pipeline.jobs import OutcomeKind, TranslationOutcome
from screen_translator.pipeline.pipeline import TranslationPipeline
from screen_translator.pipeline.server_gate import ServerGate
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.worker import TranslationWorker
from screen_translator.translation.model_client import EndpointConfig, GenerationOptions, OpenAICompatibleClient
from tests.fakes import FakeFrameSource, FakeModelClient, StallingServer, ok_response


def build(client, close=lambda: None):
    source, slots, display = FakeFrameSource(), JobSlots(), DisplayQueue()
    stage = CaptureStage(source, slots)
    registry = HandlerRegistry()
    registry.register(DialogueHandler(RegionSpec("bottom", 0, 0.5, 1, 0.5), 0.5, instruction="Translate."))
    worker = TranslationWorker(
        slots=slots, registry=registry, client=client, options=GenerationOptions(), gate=ServerGate(local=True),
        display=display, can_connect=lambda: True, on_failed=stage.notify_failed, base_size=(200, 100),
        timeout_s=10, prepare_timeout_s=300,
    )  # fmt: skip
    pipeline = TranslationPipeline(stage, worker, slots, wake_capture=source.wake, close_client=close)
    return pipeline, stage, source, display


def wait_outcome(display, timeout_s=5) -> TranslationOutcome:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        for message in display.drain():
            if isinstance(message, TranslationOutcome):
                return message
        time.sleep(0.01)
    raise AssertionError("결과가 오지 않음")


def test_hotkey_to_display_sends_only_translate_region():
    client = FakeModelClient(lambda index: ok_response())
    pipeline, stage, source, display = build(client)
    pipeline.start()
    image = np.zeros((100, 200, 3), np.uint8)
    image[50:] = 200  # 번역 영역만 밝음
    source.push(image, time.perf_counter())
    stage.request_manual(time.perf_counter())
    outcome = wait_outcome(display)
    pipeline.signal_stop()
    assert pipeline.join(2.5)
    assert outcome.kind is OutcomeKind.OK and 0 <= outcome.elapsed_s < 5

    prepare, translate = client.calls
    assert (prepare[2], translate[2]) == (300, 10)
    assert prepare[0][0].text == translate[0][0].text  # 준비 요청도 같은 지시문 (서버 캐시)
    url = translate[0][0].images[0].to_data_url()
    sent = Image.open(io.BytesIO(base64.b64decode(url.split(",")[1])))
    assert sent.size == (100, 25) and sent.getextrema() == ((200, 200),) * 3


def test_stops_quickly_even_if_server_hangs():
    with StallingServer("silent") as server:
        client = OpenAICompatibleClient(EndpointConfig(base_url=server.base_url, model="m"))
        pipeline, _, source, _ = build(client, client.close)
        pipeline.start()
        assert server.received.wait(5)  # 모델 준비 요청이 멈춰 있음 (제한 300초)
        start = time.perf_counter()
        pipeline.signal_stop()
        assert pipeline.join(2.5)
        assert time.perf_counter() - start < 1.5 and source.stopped
