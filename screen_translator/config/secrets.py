"""API 키 찾기 (SecretResolver).

설계 근거: AC-06-3, NFR-U0-18, PT-SE2.
- 키는 환경 변수 → `config/secrets.yaml` 순으로 찾는다
- 둘 다 없으면 로컬 주소에 한해 자리 채움 값을 쓴다 (로컬 Ollama 는 키 불필요)
- 키 값은 예외 메시지 · 로그에 넣지 않는다

`config/secrets.yaml` 형식 (저장소 제외, .gitignore)::

    api_keys:
      OPENAI_API_KEY: "..."
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping
from urllib.parse import urlparse

import yaml

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
PLACEHOLDER_KEY = "local-no-key"
DEFAULT_SECRETS_PATH = Path("config/secrets.yaml")


class MissingApiKey(Exception):
    """원격 주소인데 키를 찾지 못함."""


def is_local_url(url: str) -> bool:
    """주소의 호스트가 이 PC (127.0.0.1, localhost, ::1) 인지."""
    host = (urlparse(url).hostname or "").lower()
    return host in LOCAL_HOSTS


def mask(secret: str) -> str:
    """키를 화면 · 파일에 보일 때 쓰는 가림 표시."""
    return "****" if secret else ""


class SecretResolver:
    def __init__(
        self,
        secrets_path: Path = DEFAULT_SECRETS_PATH,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self._secrets_path = Path(secrets_path)
        self._environ = os.environ if environ is None else environ

    def _from_file(self, name: str) -> str | None:
        if not self._secrets_path.is_file():
            return None
        with self._secrets_path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        keys = data.get("api_keys") if isinstance(data, dict) else None
        if not isinstance(keys, dict):
            return None
        value = keys.get(name)
        return value if isinstance(value, str) and value else None

    def resolve(self, *, base_url: str, api_key_env: str | None) -> str:
        """주소에 쓸 키를 돌려준다. 원격 주소인데 키가 없으면 MissingApiKey."""
        if api_key_env:
            value = self._environ.get(api_key_env)
            if value:
                return value
            value = self._from_file(api_key_env)
            if value:
                return value
        if is_local_url(base_url):
            return PLACEHOLDER_KEY
        raise MissingApiKey(
            f"원격 주소 {base_url} 의 API 키가 없습니다. 환경 변수 "
            f"{api_key_env or '(이름 미지정)'} 또는 {self._secrets_path} 의 api_keys 에 넣어 주세요"
        )
