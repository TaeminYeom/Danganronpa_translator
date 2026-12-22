"""OpenAICompatibleClient 시험 (AC-06-2, NFR-U0-22): httpx2.MockTransport 로 서버 없이."""

from __future__ import annotations

import json
import threading
import time
from itertools import count

import httpx2
import pytest

from screen_translator.translation.model_client import (
    ChatMessage,
    EndpointConfig,
    GenerationOptions,
    ImagePart,
    ModelError,
    ModelGenerationError,
    ModelHTTPError,
    ModelTimeout,
    ModelUnavailable,
    OpenAICompatibleClient,
    can_connect,
)

from tests.fakes import StallingServer

BASE_URL = "http://127.0.0.1:11501/v1"


def sse(chunks: list[dict]) -> bytes:
    body = "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks)
    return (body + "data: [DONE]\n\n").encode("utf-8")


def chunk(content: str | None = None, reasoning: str | None = None, finish: str | None = None) -> dict:
    delta: dict = {}
    if content is not None:
        delta["content"] = content
    if reasoning is not None:
        delta["reasoning"] = reasoning
    return {
        "id": "c1",
        "object": "chat.completion.chunk",
        "created": 0,
        "model": "m",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }


def usage_chunk(prompt: int, completion: int, cached: int | None) -> dict:
    usage: dict = {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}
    if cached is not None:
        usage["prompt_tokens_details"] = {"cached_tokens": cached}
    return {"id": "c1", "object": "chat.completion.chunk", "created": 0, "model": "m", "choices": [], "usage": usage}


class Recorder:
    """요청을 기록하고 정해 둔 응답을 돌려주는 가짜 전송."""

    def __init__(self, respond):
        self.requests: list[httpx2.Request] = []
        self._respond = respond

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self._respond(request)


def make_client(respond, *, step: float = 0.1, timeout_s: float = 60.0):
    recorder = Recorder(respond)
    ticks = count()
    client = OpenAICompatibleClient(
        EndpointConfig(base_url=BASE_URL, model="test-model", api_key="secret-key", timeout_s=timeout_s),
        http_client=httpx2.Client(transport=httpx2.MockTransport(recorder)),
        clock=lambda: next(ticks) * step,
    )
    return client, recorder


def stream_response(chunks: list[dict]):
    return lambda request: httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, content=sse(chunks)
    )


MESSAGES = [ChatMessage(role="user", text="번역해 줘", images=(ImagePart(b"\x89PNG-fake"),))]


def test_stream_collects_text_times_and_usage():
    client, recorder = make_client(
        stream_response(
            [
                chunk(content='{"source": '),
                chunk(content='"x"}', finish="stop"),
                usage_chunk(2127, 73, 2123),
            ]
        )
    )
    result = client.chat(MESSAGES, GenerationOptions())

    assert result.text == '{"source": "x"}'
    assert result.reasoning_chars == 0
    assert result.first_token_s is not None and result.first_token_s > 0
    assert result.elapsed_s >= result.first_token_s
    assert (result.input_tokens, result.output_tokens, result.cached_tokens) == (2127, 73, 2123)
    assert result.finish_reason == "stop"
    assert len(recorder.requests) == 1


def test_request_body_has_think_off_limits_stream_and_image():
    client, recorder = make_client(stream_response([chunk(content="ok", finish="stop")]))
    client.chat(MESSAGES, GenerationOptions())

    body = json.loads(recorder.requests[0].content)
    assert body["model"] == "test-model"
    assert body["reasoning_effort"] == "none"
    assert body["max_tokens"] == 512
    assert body["temperature"] == 0.1
    assert body["stream"] is True
    assert body["stream_options"] == {"include_usage": True}
    parts = body["messages"][0]["content"]
    assert parts[0] == {"type": "text", "text": "번역해 줘"}
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert recorder.requests[0].url.path == "/v1/chat/completions"


def test_max_completion_tokens_param_replaces_max_tokens():
    client, recorder = make_client(stream_response([chunk(content="ok", finish="stop")]))
    client.chat(MESSAGES, GenerationOptions(max_tokens=256, max_tokens_param="max_completion_tokens"))

    body = json.loads(recorder.requests[0].content)
    assert body["max_completion_tokens"] == 256
    assert "max_tokens" not in body


def test_temperature_can_be_omitted():
    client, recorder = make_client(stream_response([chunk(content="ok", finish="stop")]))
    client.chat(MESSAGES, GenerationOptions(temperature=None, reasoning_effort="medium"))

    body = json.loads(recorder.requests[0].content)
    assert "temperature" not in body
    assert body["reasoning_effort"] == "medium"


def test_unknown_max_tokens_param_rejected():
    with pytest.raises(ValueError):
        GenerationOptions(max_tokens_param="max_output_tokens")


def test_reasoning_chunks_are_counted_and_first_token_includes_reasoning():
    client, _ = make_client(
        stream_response([chunk(reasoning="생각"), chunk(reasoning="중"), chunk(content="답", finish="stop")])
    )
    result = client.chat(MESSAGES, GenerationOptions())
    assert result.reasoning_chars == 3
    assert result.text == "답"
    assert result.first_token_s == pytest.approx(0.1)


def test_missing_usage_leaves_token_counts_empty():
    client, _ = make_client(stream_response([chunk(content="ok", finish="length")]))
    result = client.chat(MESSAGES, GenerationOptions())
    assert result.input_tokens is None and result.cached_tokens is None
    assert result.finish_reason == "length"


def test_connect_error_is_unavailable_without_retry():
    def refuse(request):
        raise httpx2.ConnectError("refused", request=request)

    client, recorder = make_client(refuse)
    with pytest.raises(ModelUnavailable):
        client.chat(MESSAGES, GenerationOptions())
    assert len(recorder.requests) == 1


def test_server_error_status_is_http_error_without_retry():
    client, recorder = make_client(lambda request: httpx2.Response(500, json={"error": {"message": "boom"}}))
    with pytest.raises(ModelHTTPError) as info:
        client.chat(MESSAGES, GenerationOptions())
    assert info.value.status_code == 500
    assert len(recorder.requests) == 1


def test_transport_timeout_is_model_timeout():
    def slow(request):
        raise httpx2.ReadTimeout("slow", request=request)

    client, recorder = make_client(slow)
    with pytest.raises(ModelTimeout):
        client.chat(MESSAGES, GenerationOptions())
    assert len(recorder.requests) == 1


def test_deadline_exceeded_during_stream_is_timeout():
    # 시계가 한 번에 40초씩 흐름 → 두 번째 조각에서 60초 마감을 넘음
    client, _ = make_client(
        stream_response([chunk(content="a"), chunk(content="b"), chunk(content="c", finish="stop")]), step=40.0
    )
    with pytest.raises(ModelTimeout):
        client.chat(MESSAGES, GenerationOptions())


def test_per_call_timeout_override_allows_long_warmup():
    client, _ = make_client(
        stream_response([chunk(content="a"), chunk(content="b", finish="stop")]), step=40.0
    )
    result = client.chat(MESSAGES, GenerationOptions(), timeout_s=300.0)
    assert result.text == "ab"


def test_reasoning_effort_can_be_omitted():
    client, recorder = make_client(stream_response([chunk(content="ok", finish="stop")]))
    client.chat(MESSAGES, GenerationOptions(reasoning_effort=None))
    assert "reasoning_effort" not in json.loads(recorder.requests[0].content)


def test_endpoint_repr_hides_api_key():
    endpoint = EndpointConfig(base_url=BASE_URL, model="m", api_key="sk-very-secret")
    assert "sk-very-secret" not in repr(endpoint)
    assert "sk-very-secret" not in str(endpoint)


def test_error_event_during_stream_is_generation_error():
    # Ollama 는 반복 제한 등으로 생성을 멈추면 스트림 안에 error 이벤트를 보냄 (상태 코드 200)
    body = (
        f"data: {json.dumps(chunk(content='ずっと'))}\n\n"
        'data: {"error": {"message": "prediction aborted, token repeat limit reached"}}\n\n'
    ).encode("utf-8")
    client, recorder = make_client(
        lambda request: httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)
    )
    with pytest.raises(ModelGenerationError, match="token repeat limit") as info:
        client.chat([ChatMessage("user", "hi")], GenerationOptions())
    assert isinstance(info.value, ModelError)
    assert len(recorder.requests) == 1  # 재시도 없음


# --- 요청 전체 마감 · 연결 닫기 (PU1-R1, R7). 실제 TCP 로 확인


def real_client(server: StallingServer, timeout_s: float) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(EndpointConfig(base_url=server.base_url, model="m", timeout_s=timeout_s))


@pytest.mark.parametrize("mode", ["silent", "partial"])
def test_stalled_server_ends_at_deadline_and_next_request_works(mode):
    with StallingServer(mode, "ok") as server:
        client = real_client(server, timeout_s=0.5)
        start = time.perf_counter()
        with pytest.raises(ModelTimeout):
            client.chat(MESSAGES, GenerationOptions())
        assert time.perf_counter() - start < 0.9  # 고치기 전에는 최대 제한의 2배
        assert server.disconnected.wait(1)  # 서버도 끊긴 것을 알고 생성을 멈출 수 있음
        assert client.chat(MESSAGES, GenerationOptions(), timeout_s=5).text == "ok"


def test_close_ends_request_in_progress():
    with StallingServer("partial") as server:
        client = real_client(server, timeout_s=30)
        errors: list[BaseException] = []

        def run() -> None:
            try:
                client.chat(MESSAGES, GenerationOptions())
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        assert server.received.wait(5)
        client.close()
        thread.join(2)
        assert not thread.is_alive() and isinstance(errors[0], ModelUnavailable)
        with pytest.raises(ModelUnavailable):
            client.chat(MESSAGES, GenerationOptions())


def test_can_connect():
    with StallingServer() as server:
        assert can_connect(server.base_url)
    assert not can_connect(server.base_url, timeout_s=0.3)
