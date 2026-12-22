"""실행 중에 쓰는 설정 묶음 (PU3-R5). 바꿀 수 없고, 설정이 바뀌면 통째로 새 것을 만든다."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from screen_translator.config.models import Profile, Settings
from screen_translator.config.secrets import is_local_url
from screen_translator.glossary.glossary import Glossary
from screen_translator.translation.model_client import EndpointConfig, GenerationOptions


@dataclass(frozen=True)
class RuntimeConfig:
    profile_id: str  # 프로필 폴더 이름. 기록 · 캐시를 나누는 이름으로도 쓴다
    settings: Settings
    profile: Profile
    glossary: Glossary | None = None
    api_key: str = field(default="", repr=False)  # 글로 출력되지 않게 함 (PU3-SE1)

    @property
    def local(self) -> bool:
        return is_local_url(self.settings.server.base_url)

    @property
    def endpoint(self) -> EndpointConfig:
        server = self.settings.server
        return EndpointConfig(
            base_url=server.base_url,
            model=server.model,
            api_key=self.api_key,
            connect_timeout_s=server.connect_timeout_s,
            timeout_s=server.timeout_s,
        )

    @property
    def options(self) -> GenerationOptions:
        generation = self.settings.generation
        return GenerationOptions(
            max_tokens=generation.max_tokens,
            temperature=generation.temperature,
            reasoning_effort=generation.reasoning_effort,
        )

    @property
    def panel_options(self) -> GenerationOptions:
        """대사가 아닌 화면. 글이 길어 최대 출력이 다르다 (BR-U4-37)."""
        return replace(self.options, max_tokens=self.settings.generation.panel_max_tokens)
