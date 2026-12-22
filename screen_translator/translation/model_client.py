"""C08 ModelClient - OpenAI 호환 `/v1/chat/completions` 호출.

설계 근거: AC-06-1, AC-06-2, NFR-U0-02 · 04 · 14, PT-R1 · R2 · P4 · P5 · P6 · P8.
- 요청은 한 번만 보낸다 (SDK 재시도 끔). 재시도는 호출하는 쪽이 정한다 (PT-R1)
- 연결 제한 + 요청 전체 마감의 2단계 제한 시간 (PT-R2). 마감이 되면 연결을 닫아, 서버가 응답 도중
  멈춰도 제한 시간 안에 끝난다 (PU1-R1). 닫은 연결은 다음 요청 때 새로 만든다
- `close()` 는 다른 스레드에서 불러 진행 중 요청을 바로 끝낸다 (PU1-R7)
- 항상 스트리밍으로 받아 첫 토큰 시간 · 전체 시간을 잰다 (PT-P4)
"""

from __future__ import annotations

import base64
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, Sequence
from urllib.parse import urlsplit

import httpx2
import openai
from openai import OpenAI


# ---------------------------------------------------------------------------
# 자료형
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ImagePart:
    """메시지에 넣을 이미지 1장."""

    data: bytes
    mime: str = "image/png"

    def to_data_url(self) -> str:
        return f"data:{self.mime};base64,{base64.b64encode(self.data).decode('ascii')}"


@dataclass(frozen=True)
class ChatMessage:
    """모델 요청 메시지."""

    role: str
    text: str
    images: tuple[ImagePart, ...] = ()


MAX_TOKENS_PARAMS = ("max_tokens", "max_completion_tokens")


@dataclass(frozen=True)
class GenerationOptions:
    """생성 옵션. 기본값은 NFR-U0-02 · 04, PT-P8."""

    max_tokens: int = 512
    # None = 보내지 않음 (서버 기본값). OpenAI gpt-6 계열은 사고를 켜면 기본값 (1) 말고는 거부
    temperature: float | None = 0.1
    reasoning_effort: str | None = "none"
    # 출력 길이 제한을 보내는 매개변수 이름. Ollama 는 max_tokens, OpenAI 새 모델 (gpt-6 계열) 은 max_completion_tokens 만 받음
    max_tokens_param: str = "max_tokens"

    def __post_init__(self) -> None:
        if self.max_tokens_param not in MAX_TOKENS_PARAMS:
            raise ValueError(f"max_tokens_param 은 {', '.join(MAX_TOKENS_PARAMS)} 중 하나: {self.max_tokens_param!r}")


@dataclass(frozen=True)
class EndpointConfig:
    """서버 주소 · 모델 · 키 · 제한 시간. 키는 문자열 표현에 나오지 않는다 (PT-SE2)."""

    base_url: str
    model: str
    api_key: str = field(default="", repr=False)
    connect_timeout_s: float = 3.0
    timeout_s: float = 60.0


@dataclass(frozen=True)
class ModelResponse:
    """모델 응답 원문과 시간 · 토큰 정보."""

    text: str
    reasoning_chars: int
    elapsed_s: float
    first_token_s: float | None
    input_tokens: int | None
    cached_tokens: int | None
    output_tokens: int | None
    finish_reason: str | None


# ---------------------------------------------------------------------------
# 예외
# ---------------------------------------------------------------------------


class ModelError(Exception):
    """모델 호출 실패의 공통 부모."""


class ModelUnavailable(ModelError):
    """서버에 연결할 수 없음 (꺼짐, 연결 끊김)."""


class ModelTimeout(ModelError):
    """제한 시간 초과."""


class ModelGenerationError(ModelError):
    """서버가 응답 도중 오류를 보냄 (예: Ollama "token repeat limit reached" 로 생성 중단)."""


class ModelHTTPError(ModelError):
    """서버가 오류 상태 코드로 응답함."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code


# ---------------------------------------------------------------------------
# 인터페이스
# ---------------------------------------------------------------------------


class ModelClient(Protocol):
    """모델 호출 인터페이스. 파이프라인 · 측정 도구는 이것만 쓴다."""

    def chat(
        self,
        messages: Sequence[ChatMessage],
        options: GenerationOptions,
        *,
        timeout_s: float | None = None,
    ) -> ModelResponse: ...


# ---------------------------------------------------------------------------
# OpenAI 호환 구현
# ---------------------------------------------------------------------------


def can_connect(base_url: str, timeout_s: float = 1.0) -> bool:
    """서버 주소에 접속만 되는지 확인한다. 서버 종류와 상관없는 TCP 연결만 쓴다 (PU1-R3)."""
    parts = urlsplit(base_url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        with socket.create_connection((parts.hostname or "", port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _to_openai_message(message: ChatMessage) -> dict[str, Any]:
    if not message.images:
        return {"role": message.role, "content": message.text}
    content: list[dict[str, Any]] = [{"type": "text", "text": message.text}]
    for image in message.images:
        content.append({"type": "image_url", "image_url": {"url": image.to_data_url()}})
    return {"role": message.role, "content": content}


def _reasoning_text(delta: Any) -> str:
    """스트림 조각의 사고 글. Ollama 는 `reasoning`, 일부 서버는 `reasoning_content` 로 보낸다."""
    for name in ("reasoning", "reasoning_content"):
        value = getattr(delta, name, None)
        if value is None:
            extra = getattr(delta, "model_extra", None) or {}
            value = extra.get(name)
        if isinstance(value, str) and value:
            return value
    return ""


class OpenAICompatibleClient:
    """OpenAI 호환 서버 (Ollama `/v1`, 외부 엔드포인트) 호출."""

    def __init__(
        self,
        endpoint: EndpointConfig,
        *,
        http_client: httpx2.Client | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._http_client = http_client
        self._clock = clock
        self._endpoint = endpoint
        self._lock = threading.Lock()
        self._closed = False
        self._client: OpenAI | None = self._make_client(endpoint)

    def _make_client(self, endpoint: EndpointConfig) -> OpenAI:
        # 주소 하나에 클라이언트 1개를 만들어 재사용 (PT-P5). 재시도 끔 (PT-R1)
        return OpenAI(
            base_url=endpoint.base_url,
            api_key=endpoint.api_key or "local-no-key",
            max_retries=0,
            timeout=httpx2.Timeout(endpoint.timeout_s, connect=endpoint.connect_timeout_s),
            http_client=self._http_client,
        )

    @property
    def endpoint(self) -> EndpointConfig:
        return self._endpoint

    def reconfigure(self, endpoint: EndpointConfig) -> None:
        """서버 · 모델 교체 (즉시 적용)."""
        with self._lock:
            self._endpoint = endpoint
            self._client = self._make_client(endpoint)

    def close(self) -> None:
        """연결을 닫아 진행 중 요청을 바로 끝낸다. 그 뒤의 요청은 ModelUnavailable."""
        with self._lock:
            self._closed = True
            client, self._client = self._client, None
        if client is not None:
            client.close()

    def _acquire(self) -> OpenAI:
        with self._lock:
            if self._closed:
                raise ModelUnavailable("연결을 닫음")
            if self._client is None:
                self._client = self._make_client(self._endpoint)
            return self._client

    def _expire(self, client: OpenAI) -> None:
        """마감이 된 요청의 연결을 닫는다. 다음 요청은 새 연결을 쓴다."""
        with self._lock:
            if self._client is client:
                self._client = None
                self._http_client = None  # 밖에서 받은 연결도 이미 닫혀 다시 쓸 수 없음
        client.close()

    def chat(
        self,
        messages: Sequence[ChatMessage],
        options: GenerationOptions,
        *,
        timeout_s: float | None = None,
    ) -> ModelResponse:
        deadline_s = timeout_s if timeout_s is not None else self._endpoint.timeout_s
        client = self._acquire()
        expired = threading.Event()

        def on_deadline() -> None:
            expired.set()
            self._expire(client)

        timer = threading.Timer(deadline_s, on_deadline)
        timer.daemon = True
        timer.start()
        try:
            return self._chat(client, messages, options, deadline_s)
        except Exception as exc:
            # 연결을 닫으면 라이브러리마다 다른 오류가 나므로, 닫은 이유로 바꿔 알린다
            if expired.is_set() and not isinstance(exc, ModelTimeout):
                raise ModelTimeout(f"응답이 {deadline_s:g}초 안에 끝나지 않음") from exc
            if self._closed and not isinstance(exc, ModelError):
                raise ModelUnavailable("연결을 닫음") from exc
            raise
        finally:
            timer.cancel()

    def _chat(
        self,
        client: OpenAI,
        messages: Sequence[ChatMessage],
        options: GenerationOptions,
        deadline_s: float,
    ) -> ModelResponse:
        kwargs: dict[str, Any] = {
            "model": self._endpoint.model,
            "messages": [_to_openai_message(m) for m in messages],
            options.max_tokens_param: options.max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            "timeout": httpx2.Timeout(deadline_s, connect=self._endpoint.connect_timeout_s),
        }
        if options.temperature is not None:
            kwargs["temperature"] = options.temperature
        if options.reasoning_effort is not None:
            kwargs["reasoning_effort"] = options.reasoning_effort

        start = self._clock()
        texts: list[str] = []
        reasoning_chars = 0
        first_token_s: float | None = None
        usage: Any = None
        finish_reason: str | None = None

        try:
            stream = client.chat.completions.create(**kwargs)
            try:
                for chunk in stream:
                    now = self._clock()
                    if now - start > deadline_s:
                        raise ModelTimeout(f"응답이 {deadline_s:g}초 안에 끝나지 않음")
                    if getattr(chunk, "usage", None) is not None:
                        usage = chunk.usage
                    for choice in chunk.choices or []:
                        delta = choice.delta
                        content = (getattr(delta, "content", None) or "") if delta else ""
                        reasoning = _reasoning_text(delta) if delta else ""
                        if first_token_s is None and (content or reasoning):
                            first_token_s = now - start
                        if content:
                            texts.append(content)
                        reasoning_chars += len(reasoning)
                        if choice.finish_reason:
                            finish_reason = choice.finish_reason
            finally:
                stream.close()
        except ModelError:
            raise
        except openai.APITimeoutError as exc:
            raise ModelTimeout(f"제한 시간 초과: {exc}") from exc
        except openai.APIConnectionError as exc:
            raise ModelUnavailable(f"서버 연결 실패: {exc}") from exc
        except openai.APIStatusError as exc:
            raise ModelHTTPError(exc.status_code, str(exc.message)) from exc
        except httpx2.TimeoutException as exc:
            raise ModelTimeout(f"제한 시간 초과: {exc}") from exc
        except httpx2.TransportError as exc:
            raise ModelUnavailable(f"서버 연결 끊김: {exc}") from exc
        except openai.APIError as exc:
            # 스트림 도중 서버가 보낸 오류 (위의 연결 · 시간 · 상태 코드 오류가 아닌 나머지)
            raise ModelGenerationError(f"서버가 생성 도중 오류를 보냄: {exc.message}") from exc

        elapsed_s = self._clock() - start
        if elapsed_s > deadline_s:
            raise ModelTimeout(f"응답이 {deadline_s:g}초 안에 끝나지 않음")

        input_tokens = getattr(usage, "prompt_tokens", None) if usage else None
        output_tokens = getattr(usage, "completion_tokens", None) if usage else None
        details = getattr(usage, "prompt_tokens_details", None) if usage else None
        cached_tokens = getattr(details, "cached_tokens", None) if details else None

        return ModelResponse(
            text="".join(texts),
            reasoning_chars=reasoning_chars,
            elapsed_s=elapsed_s,
            first_token_s=first_token_s,
            input_tokens=input_tokens,
            cached_tokens=cached_tokens,
            output_tokens=output_tokens,
            finish_reason=finish_reason,
        )
