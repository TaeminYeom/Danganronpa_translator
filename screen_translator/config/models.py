"""설정 · 프로필 자료형 (U1 domain-entities.md 1장). 값 검증은 `store.py` 가 맡는다."""

from __future__ import annotations

from dataclasses import dataclass, field

from screen_translator.handlers.image_ops import Region, RegionSpec


@dataclass(frozen=True)
class ServerSettings:
    base_url: str = "http://127.0.0.1:11501/v1"
    model: str = "gemma4:26b"
    api_key_env: str | None = None
    timeout_s: float = 10.0
    connect_timeout_s: float = 3.0
    prepare_timeout_s: float = 300.0


@dataclass(frozen=True)
class GenerationSettings:
    max_tokens: int = 512
    panel_max_tokens: int = 1536  # 정보 화면 (메뉴 · 도움말 등) 은 글이 길다
    temperature: float | None = 0.1
    reasoning_effort: str | None = "none"


@dataclass(frozen=True)
class CaptureSettings:
    interval_s: float = 0.1


@dataclass(frozen=True)
class AutoSettings:
    # 자동 인식이 완료되면 (U1 Step 16) 기본값을 켜짐으로 바꾼다 (D10)
    enabled: bool = False


@dataclass(frozen=True)
class Hotkey:
    """단축키. modifiers · vk 는 Windows `RegisterHotKey` 의 값."""

    text: str
    modifiers: int
    vk: int


_MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4}
_KEYS = {f"f{n}": 0x6F + n for n in range(1, 25)}
_KEYS |= {chr(c).lower(): c for c in (*range(ord("0"), ord("9") + 1), *range(ord("A"), ord("Z") + 1))}
_KEYS |= {
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "pause": 0x13, "scrolllock": 0x91,
}  # fmt: skip


def parse_hotkey(text: str) -> Hotkey:
    """`F9`, `Ctrl+Shift+T` 같은 글을 해석한다. 모르는 키면 ValueError."""
    parts = [p.strip().lower() for p in text.split("+")]
    modifiers = 0
    for name in parts[:-1]:
        if name not in _MODIFIERS:
            raise ValueError(f"모르는 보조 키: {name or '(빈 값)'} (Ctrl · Alt · Shift 중 하나)")
        modifiers |= _MODIFIERS[name]
    if parts[-1] not in _KEYS:
        raise ValueError(f"모르는 키: {parts[-1] or '(빈 값)'}")
    return Hotkey(text, modifiers, _KEYS[parts[-1]])


@dataclass(frozen=True)
class HotkeySettings:
    toggle_auto: Hotkey = parse_hotkey("F8")
    translate_now: Hotkey = parse_hotkey("F9")
    improve: Hotkey = parse_hotkey("Shift+F9")
    toggle_source: Hotkey = parse_hotkey("F10")


@dataclass(frozen=True)
class DisplaySettings:
    lines: int = 5
    font_size: int = 32
    always_on_top: bool = True
    show_source: bool = False


@dataclass(frozen=True)
class ContextSettings:
    """요청에 함께 보낼 직전 대사 수."""

    lines: int = 3


@dataclass(frozen=True)
class ReviewSettings:
    """재번역 루프 (BR-U3-60 ~ 69). max_retries: 다시 번역하는 최대 횟수."""

    enabled: bool = False
    max_retries: int = 1


@dataclass(frozen=True)
class Settings:
    server: ServerSettings = field(default_factory=ServerSettings)
    generation: GenerationSettings = field(default_factory=GenerationSettings)
    capture: CaptureSettings = field(default_factory=CaptureSettings)
    auto: AutoSettings = field(default_factory=AutoSettings)
    hotkeys: HotkeySettings = field(default_factory=HotkeySettings)
    display: DisplaySettings = field(default_factory=DisplaySettings)
    context: ContextSettings = field(default_factory=ContextSettings)
    review: ReviewSettings = field(default_factory=ReviewSettings)


@dataclass(frozen=True)
class CaptureTarget:
    """캡처할 대상. kind 가 window 면 process_name, monitor 면 monitor (1부터) 를 쓴다."""

    kind: str
    process_name: str | None = None
    monitor: int | None = None
    base_size: tuple[int, int] = (2560, 1440)


@dataclass(frozen=True)
class MarkerSpec:
    """화면 표시 1개 (진행 아이콘, AUTO). 선명한 픽셀이 이 비율 이상이면 보이는 것."""

    area: RegionSpec
    min_vivid_ratio: float


@dataclass(frozen=True)
class DialogueScreenSpec:
    """대사 화면 판정 값 (business-rules.md 2-4)."""

    text_area: RegionSpec
    progress_icon: MarkerSpec
    auto_mark: MarkerSpec
    min_text_ratio: float = 0.001
    same_text_max_diff: float = 0.0008
    new_dialogue_min_lost: float = 0.5
    stable_s: float = 0.5
    # 화자 이름의 자리 (BR-U3-12). 둘 다 있어야 저장된 번역을 다시 쓴다
    speaker_box: MarkerSpec | None = None  # 대사창형: 왼쪽 이름 띠. 선명한 픽셀의 비율로 형태를 구분
    speaker_line: RegionSpec | None = None  # 소설형: 대사 위의 이름 줄

    @property
    def can_compare_speaker(self) -> bool:
        return self.speaker_box is not None and self.speaker_line is not None


@dataclass(frozen=True)
class ColorMark:
    """화면을 알아보는 특징 1개: 이 자리가 거의 이 색으로 칠해져 있다 (BR-U4-02)."""

    area: RegionSpec
    color: tuple[int, int, int]  # 빨강 · 초록 · 파랑
    tolerance: int = 16  # 채널마다 허용하는 차이
    min_ratio: float = 0.9


PANEL_TYPES = ("menu", "item", "evidence")


@dataclass(frozen=True)
class PanelSpec:
    """정보 화면 (메뉴 · 아이템 · 증거품) 1개의 정의 (U4 domain-entities.md 2장)."""

    name: str
    type: str  # PANEL_TYPES 가운데 하나
    marks: tuple[ColorMark, ...]  # 모두 맞아야 이 화면
    region: Region  # 모델에 보낼 영역
    text_area: RegionSpec  # 글자가 바뀌었는지 볼 영역
    note: str = ""
    stable_s: float = 0.5
    scale: float | None = None  # None = 프로필의 scale


@dataclass(frozen=True)
class Profile:
    """게임별 값. 엔진 코드에는 게임 이름이나 좌표를 두지 않는다 (BR-U1-05)."""

    name: str
    capture_target: CaptureTarget
    translate_region: Region
    instruction: str
    dialogue_screen: DialogueScreenSpec
    scale: float = 1.0
    glossary_path: str | None = None
    panels: tuple[PanelSpec, ...] = ()
