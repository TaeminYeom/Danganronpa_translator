"""C01 ConfigStore: 설정 · 프로필 읽기와 검증 (BR-U1-01 ~ 06). 파일 변경 감시는 `reload.py`."""

from __future__ import annotations

import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Callable

import yaml

from screen_translator.config import models as m
from screen_translator.handlers.image_ops import Region, RegionError, RegionPart, RegionSpec, StackedRegion


@dataclass(frozen=True)
class ConfigIssue:
    file: str
    item: str
    reason: str

    def __str__(self) -> str:
        return f"{self.file}: {self.item}: {self.reason}" if self.item else f"{self.file}: {self.reason}"


class ConfigError(Exception):
    """설정 · 프로필 오류. 찾은 오류를 모두 담는다 (BR-U1-04)."""

    def __init__(self, issues: list[ConfigIssue]) -> None:
        super().__init__("\n".join(str(i) for i in issues))
        self.issues = issues


class ProfileNotFound(Exception):
    """프로필을 지정하지 않았거나 없음 (BR-U1-01)."""

    def __init__(self, name: str | None, available: list[str]) -> None:
        listing = ", ".join(available) or "(없음)"
        head = "프로필을 지정해 주세요 (--profile)" if name is None else f"프로필 '{name}' 이 없습니다"
        super().__init__(f"{head}. 쓸 수 있는 프로필: {listing}")
        self.available = available


class _Invalid(Exception):
    pass


Check = Callable[[Any], Any]


def _number(*, above: float | None = None, at_least: float | None = None, at_most: float | None = None) -> Check:
    def check(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise _Invalid(f"숫자여야 함: {value!r}")
        if above is not None and not value > above:
            raise _Invalid(f"{above:g} 보다 커야 함: {value!r}")
        if at_least is not None and value < at_least:
            raise _Invalid(f"{at_least:g} 이상이어야 함: {value!r}")
        if at_most is not None and value > at_most:
            raise _Invalid(f"{at_most:g} 이하여야 함: {value!r}")
        return float(value)

    return check


def _integer(at_least: int, at_most: int | None = None) -> Check:
    def check(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise _Invalid(f"정수여야 함: {value!r}")
        if value < at_least:
            raise _Invalid(f"{at_least} 이상이어야 함: {value!r}")
        if at_most is not None and value > at_most:
            raise _Invalid(f"{at_most} 이하여야 함: {value!r}")
        return value

    return check


def _boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _Invalid(f"true 또는 false 여야 함: {value!r}")
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _Invalid(f"비어 있지 않은 글이어야 함: {value!r}")
    return value.strip()


def _url(value: Any) -> str:
    text = _text(value)
    if not text.startswith(("http://", "https://")):
        raise _Invalid(f"http:// 또는 https:// 로 시작해야 함: {value!r}")
    return text


def _hotkey(value: Any) -> m.Hotkey:
    try:
        return m.parse_hotkey(_text(value))
    except ValueError as exc:
        raise _Invalid(str(exc)) from exc


def _optional(check: Check) -> Check:
    return lambda value: None if value is None else check(value)


_RATIO = _number(above=0, at_most=1)

_SETTINGS: dict[str, tuple[type, dict[str, Check]]] = {
    "server": (
        m.ServerSettings,
        {
            "base_url": _url,
            "model": _text,
            "api_key_env": _optional(_text),
            "timeout_s": _number(above=0),
            "connect_timeout_s": _number(above=0),
            "prepare_timeout_s": _number(above=0),
        },
    ),
    "generation": (
        m.GenerationSettings,
        {
            "max_tokens": _integer(1),
            "panel_max_tokens": _integer(1),
            "temperature": _optional(_number(at_least=0)),
            "reasoning_effort": _optional(_text),
        },
    ),
    "capture": (m.CaptureSettings, {"interval_s": _number(above=0)}),
    "auto": (m.AutoSettings, {"enabled": _boolean}),
    "hotkeys": (
        m.HotkeySettings,
        {"toggle_auto": _hotkey, "translate_now": _hotkey, "improve": _hotkey, "toggle_source": _hotkey},
    ),
    "display": (
        m.DisplaySettings,
        {"lines": _integer(1), "font_size": _integer(8), "always_on_top": _boolean, "show_source": _boolean},
    ),
    "context": (m.ContextSettings, {"lines": _integer(0, 20)}),
    "review": (m.ReviewSettings, {"enabled": _boolean, "max_retries": _integer(0)}),
}


class _Reader:
    """파일 하나를 읽으며 오류를 모은다."""

    def __init__(self, path: Path) -> None:
        self.file = path.as_posix()
        self.issues: list[ConfigIssue] = []

    def fail(self, item: str, reason: object) -> None:
        self.issues.append(ConfigIssue(self.file, item, str(reason)))

    def load(self, path: Path) -> dict[str, Any]:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            where = f" ({mark.line + 1}번째 줄)" if mark else ""
            self.fail("", f"YAML 형식이 맞지 않음{where}")
            return {}
        except (OSError, UnicodeDecodeError) as exc:
            self.fail("", f"읽을 수 없음: {exc}")
            return {}
        return self.mapping("", {} if data is None else data)

    def mapping(self, item: str, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.fail(item, "항목: 값 형식이어야 함")
            return {}
        return value

    def section(self, item: str, raw: Any, checks: dict[str, Check], required: tuple[str, ...] = ()) -> dict[str, Any]:
        """묶음 하나를 검증해 맞는 값만 돌려준다. 모르는 항목 · 빠진 필수 항목도 오류."""
        data = self.mapping(item, raw)
        prefix = f"{item}." if item else ""
        for name in data:
            if name not in checks:
                self.fail(f"{prefix}{name}", "모르는 항목")
        values: dict[str, Any] = {}
        for name, check in checks.items():
            if name not in data:
                if name in required and isinstance(raw, dict):
                    self.fail(f"{prefix}{name}", "필수 항목이 없음")
                continue
            try:
                values[name] = check(data[name])
            except _Invalid as exc:
                self.fail(f"{prefix}{name}", exc)
        return values


class ConfigStore:
    def __init__(
        self,
        settings_path: Path = Path("config/settings.yaml"),
        profiles_dir: Path = Path("profiles"),
    ) -> None:
        self._settings_path = Path(settings_path)
        self._profiles_dir = Path(profiles_dir)
        self._current: tuple[m.Settings, m.Profile] | None = None
        self.notices: list[str] = []

    def profiles(self) -> list[str]:
        return sorted(p.parent.name for p in self._profiles_dir.glob("*/profile.yaml"))

    def load(self, profile_name: str | None) -> tuple[m.Settings, m.Profile]:
        available = self.profiles()
        if profile_name is None or profile_name not in available:
            raise ProfileNotFound(profile_name, available)
        self.notices = []
        issues: list[ConfigIssue] = []
        settings = self._load_settings(issues)
        profile = self._load_profile(self.profile_path(profile_name), issues)
        if issues or profile is None:
            raise ConfigError(issues)
        self._current = (settings, profile)
        return self._current

    def current(self) -> tuple[m.Settings, m.Profile]:
        if self._current is None:
            raise RuntimeError("load 를 먼저 불러야 함")
        return self._current

    @property
    def settings_path(self) -> Path:
        return self._settings_path

    def profile_path(self, name: str) -> Path:
        return self._profiles_dir / name / "profile.yaml"

    @property
    def profiles_dir(self) -> Path:
        return self._profiles_dir

    def read_settings(self) -> m.Settings:
        """설정 파일만 다시 읽는다. 오류가 있으면 ConfigError."""
        issues: list[ConfigIssue] = []
        settings = self._load_settings(issues)
        if issues:
            raise ConfigError(issues)
        return settings

    def read_profile(self, name: str) -> m.Profile:
        """프로필 파일만 다시 읽는다. 오류가 있으면 ConfigError."""
        issues: list[ConfigIssue] = []
        profile = self._load_profile(self.profile_path(name), issues)
        if issues or profile is None:
            raise ConfigError(issues)
        return profile

    # ------------------------------------------------------------------ 설정

    def _load_settings(self, issues: list[ConfigIssue]) -> m.Settings:
        if not self._settings_path.is_file():
            self.notices.append(f"{self._settings_path.as_posix()} 이 없어 전부 기본값으로 실행합니다")
            return m.Settings()
        reader = _Reader(self._settings_path)
        data = reader.load(self._settings_path)
        for name in data:
            if name not in _SETTINGS:
                reader.fail(str(name), "모르는 항목")
        sections: dict[str, Any] = {}
        for name, (cls, checks) in _SETTINGS.items():
            assert set(checks) == {f.name for f in fields(cls)}
            raw = data.get(name)
            sections[name] = cls(**reader.section(name, {} if raw is None else raw, checks))
        self._check_hotkeys(reader, sections["hotkeys"], data.get("hotkeys") or {})
        issues.extend(reader.issues)
        return m.Settings(**sections)

    @staticmethod
    def _check_hotkeys(reader: _Reader, hotkeys: m.HotkeySettings, written: Any) -> None:
        """두 동작에 같은 키를 쓰면 오류 (BR-U3-78). 글자는 달라도 같은 키면 겹친 것이다."""
        names = [f.name for f in fields(hotkeys)]
        # 파일에 적은 항목의 이름으로 알리도록 적지 않은 것 (기본값) 을 먼저 본다
        names.sort(key=lambda name: isinstance(written, dict) and name in written)
        seen: dict[tuple[int, int], str] = {}
        for name in names:
            key = getattr(hotkeys, name)
            first = seen.setdefault((key.modifiers, key.vk), name)
            if first != name:
                reader.fail(f"hotkeys.{name}", f"hotkeys.{first} 와 같은 단축키: {key.text}")

    # ---------------------------------------------------------------- 프로필

    def _load_profile(self, path: Path, issues: list[ConfigIssue]) -> m.Profile | None:
        reader = _Reader(path)
        data = reader.load(path)
        if reader.issues:
            issues.extend(reader.issues)
            return None

        def nested(item: str, build: Callable[[str, Any], Any]) -> Check:
            # 안쪽 오류는 reader 에 바로 쌓이므로 여기서는 값만 돌려준다
            return lambda raw: build(item, raw)

        checks: dict[str, Check] = {
            "name": _text,
            "capture_target": nested("capture_target", lambda i, r: self._capture_target(reader, i, r)),
            "translate_region": nested("translate_region", lambda i, r: self._region(reader, i, r)),
            "scale": _RATIO,
            "instruction": _text,
            "dialogue_screen": nested("dialogue_screen", lambda i, r: self._dialogue_screen(reader, i, r)),
            "glossary_path": _optional(_text),
            "panels": lambda raw: self._panels(reader, raw),
        }
        required = ("capture_target", "translate_region", "instruction", "dialogue_screen")
        values = reader.section("", data, checks, required)
        if reader.issues:
            issues.extend(reader.issues)
            return None
        values.setdefault("name", path.parent.name)
        return m.Profile(**values)

    def _panels(self, reader: _Reader, raw: Any) -> tuple[m.PanelSpec, ...]:
        if raw is None:
            return ()
        if not isinstance(raw, list):
            raise _Invalid("화면 정의의 목록이어야 함")
        found: list[m.PanelSpec] = []
        for number, one in enumerate(raw):
            name = one.get("name") if isinstance(one, dict) else None
            item = f"panels[{name if isinstance(name, str) and name else number}]"
            spec = self._panel(reader, item, one)
            if spec is not None and any(spec.name == other.name for other in found):
                reader.fail(f"{item}.name", "같은 이름의 화면이 이미 있음")
            elif spec is not None:
                found.append(spec)
        return tuple(found)

    def _panel(self, reader: _Reader, item: str, raw: Any) -> m.PanelSpec | None:
        def kind(value: Any) -> str:
            if value not in m.PANEL_TYPES:
                raise _Invalid(f"{' · '.join(m.PANEL_TYPES)} 중 하나여야 함: {value!r}")
            return value

        def color(value: Any) -> tuple[int, ...]:
            if not isinstance(value, list) or len(value) != 3:
                raise _Invalid(f"[빨강, 초록, 파랑] 형식이어야 함: {value!r}")
            return tuple(_integer(0, 255)(v) for v in value)

        def marks(value: Any) -> tuple[m.ColorMark, ...]:
            if not isinstance(value, list) or not value:
                raise _Invalid("특징이 1개 이상인 목록이어야 함")
            extra: dict[str, Check] = {"color": color, "tolerance": _integer(0, 255), "min_ratio": _RATIO}
            made = []
            for number, one in enumerate(value):
                where = f"{item}.marks[{number}]"
                found = self._area(reader, where, one, extra)
                if found and "color" not in found:
                    reader.fail(f"{where}.color", "필수 항목이 없음")
                elif found:
                    made.append(m.ColorMark(**found))
            return tuple(made)

        def text_area(value: Any) -> RegionSpec | None:
            found = self._area(reader, f"{item}.text_area", value)
            return found["area"] if found else None

        before = len(reader.issues)
        checks: dict[str, Check] = {
            "name": _text,
            "type": kind,
            "marks": marks,
            "region": lambda value: self._region(reader, f"{item}.region", value),
            "text_area": text_area,
            "note": _text,
            "stable_s": _number(above=0),
            "scale": _RATIO,
        }
        values = reader.section(item, raw, checks, ("name", "type", "marks", "region", "text_area"))
        return m.PanelSpec(**values) if len(reader.issues) == before else None

    def _capture_target(self, reader: _Reader, item: str, raw: Any) -> m.CaptureTarget | None:
        def kind(value: Any) -> str:
            if value not in ("window", "monitor"):
                raise _Invalid(f"window 또는 monitor 여야 함: {value!r}")
            return value

        def size(value: Any) -> tuple[int, int]:
            if not isinstance(value, list) or len(value) != 2:
                raise _Invalid(f"[너비, 높이] 형식이어야 함: {value!r}")
            return (_integer(1)(value[0]), _integer(1)(value[1]))

        before = len(reader.issues)
        checks = {"kind": kind, "process_name": _text, "monitor": _integer(1), "base_size": size}
        values = reader.section(item, raw, checks, ("kind",))
        needed = {"window": "process_name", "monitor": "monitor"}.get(values.get("kind", ""))
        if needed and needed not in raw:
            reader.fail(f"{item}.{needed}", f"kind 가 {values['kind']} 이면 필요함")
        return m.CaptureTarget(**values) if len(reader.issues) == before else None

    def _area(self, reader: _Reader, item: str, raw: Any, extra: dict[str, Check] | None = None) -> dict | None:
        """비율 좌표 1개. 맞으면 {"area": RegionSpec, 추가 항목}."""
        before = len(reader.issues)
        names = ("x", "y", "width", "height")
        checks: dict[str, Check] = {n: _number() for n in names} | (extra or {})
        values = reader.section(item, raw, checks, names)
        if len(reader.issues) != before:
            return None
        spec = RegionSpec(item, *(values.pop(n) for n in names))
        try:
            spec.validate()
        except RegionError as exc:
            reader.fail(item, exc)
            return None
        return {"area": spec, **values}

    def _region(self, reader: _Reader, item: str, raw: Any) -> Region | None:
        if not isinstance(raw, dict) or "parts" not in raw:
            found = self._area(reader, item, raw)
            return found["area"] if found else None

        def rotate(value: Any) -> int:
            if value not in (0, 90, 180, 270) or isinstance(value, bool):
                raise _Invalid(f"0 · 90 · 180 · 270 중 하나여야 함: {value!r}")
            return value

        reader.section(item, raw, {"parts": lambda v: v})
        parts = raw["parts"]
        if not isinstance(parts, list) or not parts:
            reader.fail(f"{item}.parts", "조각이 1개 이상인 목록이어야 함")
            return None
        found = [self._area(reader, f"{item}.parts[{n}]", part, {"rotate": rotate}) for n, part in enumerate(parts)]
        if any(f is None for f in found):
            return None
        return StackedRegion(item, tuple(RegionPart(f["area"], f.get("rotate", 0)) for f in found if f))

    def _dialogue_screen(self, reader: _Reader, item: str, raw: Any) -> m.DialogueScreenSpec | None:
        def area(name: str) -> Check:
            def check(value: Any) -> RegionSpec | None:
                found = self._area(reader, f"{item}.{name}", value)
                return found["area"] if found else None

            return check

        def marker(name: str) -> Check:
            def check(value: Any) -> m.MarkerSpec | None:
                where = f"{item}.{name}"
                values = reader.section(where, value, {"area": area(f"{name}.area"), "min_vivid_ratio": _RATIO},
                                        ("area", "min_vivid_ratio"))  # fmt: skip
                return m.MarkerSpec(**values) if len(values) == 2 else None

            return check

        before = len(reader.issues)
        checks: dict[str, Check] = {
            "text_area": area("text_area"),
            "progress_icon": marker("progress_icon"),
            "auto_mark": marker("auto_mark"),
            "min_text_ratio": _RATIO,
            "same_text_max_diff": _RATIO,
            "new_dialogue_min_lost": _RATIO,
            "stable_s": _number(above=0),
            "speaker_box": marker("speaker_box"),
            "speaker_line": area("speaker_line"),
        }
        values = reader.section(item, raw, checks, ("text_area", "progress_icon", "auto_mark"))
        return m.DialogueScreenSpec(**values) if len(reader.issues) == before else None
