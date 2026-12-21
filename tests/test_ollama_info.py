"""OllamaInfo.unload 시험: httpx2.MockTransport 로 서버 없이."""

from __future__ import annotations

import json

import httpx2
import pytest

from tools.bench.ollama_info import OllamaInfo, ServerUnreachable

URL = "http://127.0.0.1:11501"


class FakeServer:
    """/api/ps 와 /api/generate (keep_alive 0) 를 흉내. ignore_first = 첫 내리기 요청은 무시."""

    def __init__(self, loaded: list[str], *, ignore_first: int = 0, never: bool = False):
        self.loaded = list(loaded)
        self.ignore = ignore_first
        self.never = never
        self.posts: list[dict] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/ps":
            return httpx2.Response(200, json={"models": [{"name": n, "size_vram": 1} for n in self.loaded]})
        if request.url.path == "/api/generate":
            body = json.loads(request.content)
            self.posts.append(body)
            if self.ignore:
                self.ignore -= 1
            elif not self.never:
                self.loaded = [n for n in self.loaded if n != body["model"]]
            return httpx2.Response(200, json={"done": True})
        return httpx2.Response(404)


def make(server: FakeServer) -> tuple[OllamaInfo, list[float]]:
    sleeps: list[float] = []
    info = OllamaInfo(URL, client=httpx2.Client(transport=httpx2.MockTransport(server)))
    return info, sleeps


def test_unload_sends_keep_alive_zero_and_waits_until_gone():
    server = FakeServer(["a", "b"])
    info, sleeps = make(server)
    assert info.unload("a", sleep=sleeps.append) is True
    assert server.posts == [{"model": "a", "keep_alive": 0}]
    assert server.loaded == ["b"]


def test_unload_retries_once_when_first_request_is_ignored():
    server = FakeServer(["a"], ignore_first=1)
    info, sleeps = make(server)
    assert info.unload("a", wait_s=2, interval_s=0.5, sleep=sleeps.append) is True
    assert len(server.posts) == 2
    assert sum(sleeps) == 1.0  # 절반 (1초) 을 기다린 뒤 다시 요청


def test_unload_gives_up_after_wait():
    server = FakeServer(["a"], never=True)
    info, sleeps = make(server)
    assert info.unload("a", wait_s=2, interval_s=0.5, sleep=sleeps.append) is False
    assert len(server.posts) == 2
    assert sum(sleeps) == 2.0


def test_unload_server_error_is_unreachable():
    info = OllamaInfo(URL, client=httpx2.Client(transport=httpx2.MockTransport(lambda r: httpx2.Response(500))))
    with pytest.raises(ServerUnreachable):
        info.unload("a", sleep=lambda s: None)
