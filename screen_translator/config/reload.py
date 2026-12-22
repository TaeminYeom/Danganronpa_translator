"""S3 ConfigReloader: 설정 · 프로필 · 용어집 파일이 바뀌면 재시작 없이 적용한다 (BR-U3-70 ~ 85, PU3-R5).

파일을 하나씩 전체 검사하고, 오류가 하나라도 있으면 그 파일의 변경을 모두 적용하지 않는다.
`check()` 는 스레드 없이 한 번씩 부를 수 있다 (PU3-T1).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import Any, Callable

from screen_translator.config.runtime import RuntimeConfig
from screen_translator.config.secrets import MissingApiKey, SecretResolver
from screen_translator.config.store import ConfigError, ConfigIssue, ConfigStore
from screen_translator.glossary.glossary import Glossary
from screen_translator.glossary.loader import load_glossary
from screen_translator.handlers.dialogue import DialogueHandler

log = logging.getLogger(__name__)

INTERVAL_S = 0.5
MISSING_CHECKS = 3  # 편집기가 저장하면서 잠깐 지우는 것과 구분한다 (BR-U3-73)

SETTINGS, PROFILE, GLOSSARY = "settings", "profile", "glossary"

_Signature = tuple[int, int] | None  # (고친 시각, 크기). None = 파일 없음


def _signature(path: Path | None) -> _Signature:
    try:
        found = path.stat() if path else None
    except OSError:
        return None
    return (found.st_mtime_ns, found.st_size) if found else None


def changed_items(old: Any, new: Any, prefix: str = "") -> list[str]:
    """값이 다른 항목의 이름 (`display.lines`)."""
    found = []
    for f in fields(old):
        a, b = getattr(old, f.name), getattr(new, f.name)
        if a == b:
            continue
        name = f"{prefix}{f.name}"
        nested = is_dataclass(a) and type(a) is type(b)
        found += changed_items(a, b, f"{name}.") if nested else [name]
    return found


def glossary_too_long(config: RuntimeConfig) -> str | None:
    """용어집만으로 요청 한도를 넘으면 사용자에게 보일 안내 (BR-U3-34)."""
    profile = config.profile
    handler = DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction)
    return handler.prompt.too_long(config.glossary) if config.glossary is not None else None


class _Watched:
    """지켜보는 파일 1개."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.applied = self.seen = _signature(path)
        self.steady = 0  # 같은 상태로 본 횟수

    def settled(self) -> bool:
        """바뀐 뒤 저장이 끝났으면 (두 번 이어서 같음) 한 번만 True."""
        now = _signature(self.path)
        self.steady = self.steady + 1 if now == self.seen else 0
        self.seen = now
        if now == self.applied:
            return False
        if self.steady < (1 if now is not None else MISSING_CHECKS):
            return False
        self.applied = now
        return True


class ConfigReloader:
    def __init__(
        self,
        config: RuntimeConfig,
        store: ConfigStore,
        secrets: SecretResolver,
        *,
        apply: Callable[[RuntimeConfig, RuntimeConfig], None],
        report: Callable[[list[ConfigIssue]], None],
    ) -> None:
        """apply(이전, 새 묶음), report(지금 남아 있는 오류) 는 감시 스레드에서 불린다."""
        self._config = config
        self._store = store
        self._secrets = secrets
        self._apply = apply
        self._report = report
        self._files = {
            SETTINGS: _Watched(store.settings_path),
            PROFILE: _Watched(store.profile_path(config.profile_id)),
            GLOSSARY: _Watched(self._glossary_path(config.profile.glossary_path)),
        }
        self._waiting_glossary: _Watched | None = None  # 프로필이 가리키지만 아직 읽지 못한 새 용어집
        self._issues: dict[str, list[ConfigIssue]] = {}
        self._read = {SETTINGS: self._read_settings, PROFILE: self._read_profile, GLOSSARY: self._read_glossary}

    def _glossary_path(self, name: str | None) -> Path | None:
        return self._store.profiles_dir / self._config.profile_id / name if name else None

    def run(self, stop: threading.Event) -> None:
        while not stop.wait(INTERVAL_S):
            try:
                self.check()
            except Exception:
                log.exception("설정 감시 오류", extra={"repeat_key": "reload"})

    def check(self) -> None:
        """바뀐 파일을 찾아 적용한다."""
        ready = [name for name, watched in self._files.items() if watched.settled()]
        waiting = self._waiting_glossary
        if waiting is not None and waiting.settled() and PROFILE not in ready:
            ready.append(PROFILE)  # 새 용어집을 고쳤으니 프로필의 변경을 다시 시도
        for name in ready:
            self._reload(name)

    def _reload(self, name: str) -> None:
        before = dict(self._issues)
        old, path = self._config, self._files[name].path
        try:
            if _signature(path) is None:
                raise ConfigError([ConfigIssue(path.as_posix() if path else name, "", "파일이 없음")])
            new = self._read[name]()
        except ConfigError as exc:
            self._issues[name] = exc.issues
            log.warning("설정 오류, 이전 값을 유지:\n%s", exc)
        else:
            self._issues.pop(name, None)
            self._use(name, old, new)
        if self._issues != before:
            self._report([issue for issues in self._issues.values() for issue in issues])

    def _use(self, name: str, old: RuntimeConfig, new: RuntimeConfig) -> None:
        if new.profile.glossary_path != old.profile.glossary_path:
            self._files[GLOSSARY] = _Watched(self._glossary_path(new.profile.glossary_path))
            self._issues.pop(GLOSSARY, None)
        changed = [
            *changed_items(old.settings, new.settings),
            *changed_items(old.profile, new.profile),
            *(["용어집"] if new.glossary is not old.glossary else []),
        ]
        self._config = new
        if changed:
            log.info("설정 적용 (%s): %s", name, ", ".join(changed))
            self._apply(old, new)

    # -------------------------------------------------------------- 파일별 읽기

    def _read_settings(self) -> RuntimeConfig:
        settings, api_key = self._store.read_settings(), self._config.api_key
        server, old = settings.server, self._config.settings.server
        if (server.base_url, server.api_key_env) != (old.base_url, old.api_key_env):
            try:
                api_key = self._secrets.resolve(base_url=server.base_url, api_key_env=server.api_key_env)
            except MissingApiKey as exc:
                file = self._store.settings_path.as_posix()
                raise ConfigError([ConfigIssue(file, "server.api_key_env", str(exc))]) from exc
        return replace(self._config, settings=settings, api_key=api_key)

    def _read_profile(self) -> RuntimeConfig:
        profile = self._store.read_profile(self._config.profile_id)
        glossary, self._waiting_glossary = self._config.glossary, None
        if profile.glossary_path != self._config.profile.glossary_path:
            path = self._glossary_path(profile.glossary_path)
            try:
                glossary = self._load(path) if path else None
            except ConfigError:
                self._waiting_glossary = _Watched(path)
                raise
        new = replace(self._config, profile=profile, glossary=glossary)
        self._check_length(new, self._store.profile_path(self._config.profile_id))
        return new

    def _read_glossary(self) -> RuntimeConfig:
        path = self._files[GLOSSARY].path
        assert path is not None
        new = replace(self._config, glossary=self._load(path))
        self._check_length(new, path)
        return new

    @staticmethod
    def _load(path: Path) -> Glossary:
        if not path.is_file():
            raise ConfigError([ConfigIssue(path.as_posix(), "", "용어집 파일이 없음")])
        return load_glossary(path)

    @staticmethod
    def _check_length(config: RuntimeConfig, path: Path) -> None:
        if too_long := glossary_too_long(config):
            raise ConfigError([ConfigIssue(path.as_posix(), "", too_long)])
