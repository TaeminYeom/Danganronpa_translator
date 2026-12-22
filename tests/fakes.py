"""시험용 가짜 (NFR-U0-22, NFR-U1-20)."""

from __future__ import annotations

import json
import socket
import threading
from dataclasses import replace
from typing import Callable, Sequence

from screen_translator.capture.source import LatestFrame
from screen_translator.config.models import CaptureTarget, Profile, ServerSettings, Settings
from screen_translator.config.runtime import RuntimeConfig
from screen_translator.handlers.image_ops import FULL_REGION, Region
from screen_translator.translation.model_client import ChatMessage, GenerationOptions, ModelResponse
from tools.bench.ollama_info import LoadedModel, ServerUnreachable

GOOD_TEXT = '{"speaker_source": "ウサミ", "speaker_translation": "우사미", "source": "はい", "translation": "네"}'


def ok_response(text: str = GOOD_TEXT, elapsed_s: float = 1.0) -> ModelResponse:
    return ModelResponse(
        text=text,
        reasoning_chars=0,
        elapsed_s=elapsed_s,
        first_token_s=elapsed_s / 2,
        input_tokens=2127,
        cached_tokens=0,
        output_tokens=73,
        finish_reason="stop",
    )


def small_config(
    size: tuple[int, int], *, local: bool = True, region: Region = FULL_REGION, scale: float = 1.0, **changes
) -> RuntimeConfig:
    """작은 화면 전체를 번역하는 설정. 이름 위치가 없어 캐시를 쓰지 않는다. changes 는 RuntimeConfig 의 항목."""
    from tests.screens import SPEC

    screen = replace(SPEC, speaker_box=None, speaker_line=None)
    profile = Profile("시험", CaptureTarget("monitor", monitor=1, base_size=size), region, "Translate.", screen, scale)
    server = ServerSettings() if local else ServerSettings(base_url="https://example.invalid/v1")
    return replace(RuntimeConfig("game", Settings(server=server), profile), **changes)


class FakeKeeper:
    """저장한 것을 메모리에 모으는 RecordKeeper. found 는 캐시 조회 결과."""

    def __init__(self) -> None:
        self.store = self
        self.saved: list = []
        self.refreshed: list = []
        self.found: list = []
        self.ok = True
        self.closed = False

    def find(self, profile, shape):
        return list(self.found)

    def save(self, request, glossary) -> bool:
        self.saved.append(request)
        return self.ok

    def refresh_candidates(self, profile, glossary) -> bool:
        self.refreshed.append(glossary)
        return True

    def close(self) -> None:
        self.closed = True


class FakeModelClient:
    """미리 정한 응답 · 예외를 차례로 돌려주고 받은 요청을 기록한다."""

    def __init__(
        self, script: Sequence[ModelResponse | BaseException] | Callable[[int], ModelResponse | BaseException]
    ):
        self._script = script
        self.calls: list[tuple[list[ChatMessage], GenerationOptions, float | None]] = []

    def chat(self, messages, options, *, timeout_s=None) -> ModelResponse:
        index = len(self.calls)
        self.calls.append((list(messages), options, timeout_s))
        item = self._script(index) if callable(self._script) else self._script[index]
        if isinstance(item, BaseException):
            raise item
        return item


class FakeOllamaInfo:
    def __init__(
        self,
        *,
        alive: bool = True,
        loaded: Sequence[LoadedModel] = (),
        alive_after_failures: bool = True,
    ) -> None:
        self.alive = alive
        self.loaded = list(loaded)
        self.alive_after_failures = alive_after_failures
        self.alive_checks = 0
        self.unloaded: list[str] = []
        self.stuck: set[str] = set()  # unload 해도 내려가지 않는 모델

    def version(self) -> str:
        if not self.alive:
            raise ServerUnreachable("down")
        return "0.40.25"

    def is_alive(self) -> bool:
        self.alive_checks += 1
        return self.alive_after_failures

    def loaded_models(self) -> list[LoadedModel]:
        if not self.alive:
            raise ServerUnreachable("down")
        return list(self.loaded)

    def model_digest(self, name: str) -> str | None:
        return "sha256:fake"

    def unload(self, name: str) -> bool:
        self.unloaded.append(name)
        if name in self.stuck:
            return False
        self.loaded = [m for m in self.loaded if m.name != name]
        return True


class StallingServer:
    """실제 TCP 서버. 요청마다 `script` 의 동작을 하나씩 쓴다 (PU1-R1 시험).

    - "silent": 아무것도 보내지 않음 / "partial": 응답을 조금 보내고 멈춤 / 그 밖의 글: 정상 응답 본문
    """

    def __init__(self, *script: str) -> None:
        self._script = list(script)
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.base_url = f"http://127.0.0.1:{self._listener.getsockname()[1]}/v1"
        self.received = threading.Event()  # 요청이 도착함
        self.disconnected = threading.Event()  # 클라이언트가 연결을 끊음
        threading.Thread(target=self._accept, daemon=True).start()

    def __enter__(self) -> "StallingServer":
        return self

    def __exit__(self, *exc: object) -> None:
        self._listener.close()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with conn, conn.makefile("rb") as reader:
            try:
                while self._read_request(reader):
                    mode = self._script.pop(0)
                    self.received.set()
                    head = b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                    if mode == "partial":
                        conn.sendall(head + b"\r\n" + _sse_chunk("{"))
                    elif mode != "silent":
                        body = _sse_chunk(mode) + b"data: [DONE]\n\n"
                        conn.sendall(head + b"Content-Length: %d\r\n\r\n" % len(body) + body)
            except OSError:
                pass
        self.disconnected.set()

    @staticmethod
    def _read_request(reader) -> bool:
        length = 0
        line = reader.readline()
        if not line:
            return False
        while line not in (b"\r\n", b""):
            if line.lower().startswith(b"content-length:"):
                length = int(line.split(b":")[1])
            line = reader.readline()
        reader.read(length)
        return True


def _sse_chunk(content: str) -> bytes:
    chunk = {
        "id": "c1", "object": "chat.completion.chunk", "created": 0, "model": "m",
        "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}],
    }  # fmt: skip
    return f"data: {json.dumps(chunk)}\n\n".encode()


class FakeClock:
    """직접 움직이는 시계."""

    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeCapturer:
    """열고 닫은 기록만 남기는 가짜 캡처. `error` 를 넣으면 열 때 실패한다."""

    def __init__(self) -> None:
        self.crop = None
        self.closed = False
        self.opened: list[dict] = []
        self.closes = 0
        self.error: Exception | None = None

    def open(self, **target) -> None:
        if self.error:
            raise self.error
        self.closed = False
        self.opened.append(target)

    def close(self) -> None:
        self.closes += 1

    def configure(self, **values) -> None:
        self.configured = values


class FakeFrameSource:
    """시험이 넣은 화면을 주는 가짜 FrameSource. 실제 `LatestFrame` 을 그대로 쓴다."""

    def __init__(self) -> None:
        self.frames = LatestFrame()
        self.ticks = 0
        self.stopped = False

    def push(self, image, captured_at: float) -> None:
        self.frames.publish(image, captured_at)

    def wait_new(self, after_no, timeout_s):
        return self.frames.wait_new(after_no, timeout_s)

    def latest(self):
        return self.frames.latest()

    def wake(self) -> None:
        self.frames.wake()

    def tick(self) -> None:
        self.ticks += 1

    def start(self) -> None:
        self.tick()

    def stop(self) -> None:
        self.stopped = True
