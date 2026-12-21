"""SecretResolver 시험 (AC-06-3 규칙, NFR-U0-18)."""

from __future__ import annotations

import pytest

from screen_translator.config.secrets import (
    PLACEHOLDER_KEY,
    MissingApiKey,
    SecretResolver,
    is_local_url,
    mask,
)

REMOTE = "https://api.example.com/v1"
LOCAL = "http://127.0.0.1:11501/v1"


def write_secrets(tmp_path, key: str):
    path = tmp_path / "secrets.yaml"
    path.write_text(f"api_keys:\n  MY_KEY: \"{key}\"\n", encoding="utf-8")
    return path


def test_environment_variable_wins_over_file(tmp_path):
    resolver = SecretResolver(write_secrets(tmp_path, "from-file"), environ={"MY_KEY": "from-env"})
    assert resolver.resolve(base_url=REMOTE, api_key_env="MY_KEY") == "from-env"


def test_file_used_when_environment_missing(tmp_path):
    resolver = SecretResolver(write_secrets(tmp_path, "from-file"), environ={})
    assert resolver.resolve(base_url=REMOTE, api_key_env="MY_KEY") == "from-file"


def test_local_url_without_key_gets_placeholder(tmp_path):
    resolver = SecretResolver(tmp_path / "none.yaml", environ={})
    assert resolver.resolve(base_url=LOCAL, api_key_env=None) == PLACEHOLDER_KEY


def test_remote_url_without_key_fails(tmp_path):
    resolver = SecretResolver(tmp_path / "none.yaml", environ={})
    with pytest.raises(MissingApiKey):
        resolver.resolve(base_url=REMOTE, api_key_env="MY_KEY")


def test_error_message_never_contains_a_key(tmp_path):
    # 다른 이름의 키만 있는 파일: 메시지에 파일 안의 키가 나오면 안 됨
    path = tmp_path / "secrets.yaml"
    path.write_text('api_keys:\n  OTHER: "sk-hidden"\n', encoding="utf-8")
    resolver = SecretResolver(path, environ={})
    with pytest.raises(MissingApiKey) as info:
        resolver.resolve(base_url=REMOTE, api_key_env="MY_KEY")
    assert "sk-hidden" not in str(info.value)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://127.0.0.1:11501/v1", True),
        ("http://localhost:11434/v1", True),
        ("http://[::1]:11434/v1", True),
        ("http://192.168.0.10:11434/v1", False),
        ("https://api.example.com/v1", False),
    ],
)
def test_is_local_url(url, expected):
    assert is_local_url(url) is expected


def test_mask():
    assert mask("sk-abc") == "****"
    assert mask("") == ""
