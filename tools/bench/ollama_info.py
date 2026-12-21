"""Ollama 전용 정보 조회 (OllamaInfo). ModelClient 와 분리 (NFR Design Q12 A).

설계 근거: NFR-U0-10 · 13, PT-S2, PT-R3 (서버 상태 확인), BR-U0-27 (모델 로드 확인).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

import httpx2


class ServerUnreachable(Exception):
    """Ollama 서버에 연결할 수 없음."""


@dataclass(frozen=True)
class LoadedModel:
    name: str
    size_vram: int
    context_length: int | None
    expires_at: str | None


class OllamaInfo:
    def __init__(self, ollama_url: str, *, client: httpx2.Client | None = None, timeout_s: float = 5.0) -> None:
        self._url = ollama_url.rstrip("/")
        self._client = client or httpx2.Client(timeout=timeout_s)

    def _get(self, path: str) -> dict:
        try:
            response = self._client.get(f"{self._url}{path}")
            response.raise_for_status()
            return response.json()
        except (httpx2.HTTPError, ValueError) as exc:
            raise ServerUnreachable(f"{self._url}{path}: {exc}") from exc

    def version(self) -> str:
        return str(self._get("/api/version").get("version", ""))

    def is_alive(self) -> bool:
        try:
            self.version()
        except ServerUnreachable:
            return False
        return True

    def loaded_models(self) -> list[LoadedModel]:
        models = self._get("/api/ps").get("models") or []
        return [
            LoadedModel(
                name=str(m.get("name", "")),
                size_vram=int(m.get("size_vram") or 0),
                context_length=m.get("context_length"),
                expires_at=m.get("expires_at"),
            )
            for m in models
        ]

    def unload(
        self,
        name: str,
        *,
        wait_s: float = 15.0,
        interval_s: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
    ) -> bool:
        """모델을 VRAM 에서 내림 (`keep_alive: 0`). 목록에서 사라질 때까지 기다리고, 사라졌으면 True.

        요청이 받아들여져도 내려가지 않는 경우가 있어 (Step 14 에서 확인) 절반을 기다린 뒤 한 번 더 요청한다.
        """
        waited = 0.0
        for attempt in range(2):
            try:
                response = self._client.post(f"{self._url}/api/generate", json={"model": name, "keep_alive": 0})
                response.raise_for_status()
            except httpx2.HTTPError as exc:
                raise ServerUnreachable(f"{self._url}/api/generate: {exc}") from exc
            limit = wait_s / 2 if attempt == 0 else wait_s
            while True:
                if all(m.name != name for m in self.loaded_models()):
                    return True
                if waited >= limit:
                    break
                sleep(interval_s)
                waited += interval_s
        return False

    def model_digest(self, name: str) -> str | None:
        for m in self._get("/api/tags").get("models") or []:
            if m.get("name") == name or m.get("model") == name:
                return m.get("digest")
        return None


class ExternalServerInfo:
    """Ollama 가 아닌 OpenAI 호환 서버 (`server.type: openai`) 용. Ollama 전용 조회를 하지 않는다.

    VRAM 정보가 없으므로 비울 모델도 없고, 버전 · digest 는 알 수 없음으로 남긴다.
    서버 상태는 요청 결과로만 판단한다 (연속 실패 시 조합 중단은 그대로, 세션 중단은 하지 않음).
    """

    def version(self) -> str:
        return "(버전 조회 안 함)"

    def is_alive(self) -> bool:
        return True

    def loaded_models(self) -> list[LoadedModel]:
        return []

    def model_digest(self, name: str) -> str | None:
        return None

    def unload(self, name: str) -> bool:
        return True
