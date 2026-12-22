"""S4 AppBootstrap: 설정 읽기 → 구성 → 실행 → 종료 (흐름 1, PU1-R7)."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
from dataclasses import fields
from pathlib import Path
from typing import Callable, Sequence

from PIL import Image  # noqa: F401  (번역 스레드의 첫 사용이 늦지 않게 미리 불러옴)
from PySide6.QtWidgets import QApplication

from screen_translator.capture.source import LatestFrame
from screen_translator.capture.supervisor import CaptureSupervisor
from screen_translator.capture.window_capturer import WindowCapturer
from screen_translator.capture.window_finder import WindowInfo, find_window
from screen_translator.config.models import CaptureTarget, Profile, Settings
from screen_translator.config.reload import ConfigReloader, glossary_too_long
from screen_translator.config.runtime import RuntimeConfig
from screen_translator.config.secrets import MissingApiKey, SecretResolver, is_local_url
from screen_translator.config.store import ConfigError, ConfigIssue, ConfigStore, ProfileNotFound
from screen_translator.control.hotkeys import HotkeyManager
from screen_translator.control.service import ControlService
from screen_translator.display.board import DisplayBoard, DisplayOptions
from screen_translator.display.messages import DisplayQueue, StatusKind
from screen_translator.display.window import TranslationWindow
from screen_translator.display.window_state import WindowStateStore
from screen_translator.glossary.loader import open_glossary
from screen_translator.logs import add_secret, close_logging, setup_logging
from screen_translator.pipeline.capture_stage import CaptureObserver, CaptureStage
from screen_translator.pipeline.last_dialogue import LastDialogueHolder
from screen_translator.pipeline.pipeline import TranslationPipeline
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.worker import TranslationWorker
from screen_translator.single_instance import SingleInstance
from screen_translator.storage.store import TranslationStore
from screen_translator.storage.text_files import RecordKeeper, TextFiles
from screen_translator.translation.model_client import OpenAICompatibleClient, can_connect

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
JOIN_S = 2.5  # 종료할 때 모든 스레드를 합쳐 기다리는 시간

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_ALREADY_RUNNING = 3


def external_notice(base_url: str) -> str:
    return (
        f"외부 서버 ({base_url}) 를 사용합니다. 화면 이미지와 대사, 용어집, 직전 대사가 외부로 전송됩니다"
    )


def run_steps(steps: Sequence[tuple[str, Callable[[], object]]]) -> None:
    """종료 단계를 차례로 한다. 하나가 실패해도 다음을 진행한다."""
    for name, step in steps:
        try:
            step()
        except Exception:
            log.exception("종료 단계 실패: %s", name)


def _finder(target: CaptureTarget) -> Callable[[], WindowInfo | None] | None:
    """게임 창을 찾는 함수. None 이면 모니터를 캡처한다."""
    name = target.process_name
    return (lambda: find_window(name)) if name and target.kind == "window" else None


class App:
    """구성 요소를 만들어 연결한다. 녹화 도구도 observers 를 넣어 이것을 그대로 쓴다."""

    def __init__(
        self,
        config: RuntimeConfig,
        store: ConfigStore,
        secrets: SecretResolver,
        records: TranslationStore,
        *,
        root: Path = ROOT,
        observers: tuple[CaptureObserver, ...] = (),
    ) -> None:
        settings, target = config.settings, config.profile.capture_target
        self._settings = settings
        self._display = DisplayQueue()
        self._stopped = False

        frames = LatestFrame()
        capturer = WindowCapturer(frames, base_size=target.base_size, interval_s=settings.capture.interval_s)
        self._source = CaptureSupervisor(
            frames,
            capturer,
            find=_finder(target),
            monitor=target.monitor,
            on_searching=lambda active: self._display.show_status(StatusKind.SEARCHING_WINDOW, active),
            on_stalled=lambda active: self._display.show_status(StatusKind.CAPTURE_ERROR, active),
            on_opened=lambda: self._stage.reset_detection(),
        )
        slots, last = JobSlots(), LastDialogueHolder()
        self._stage = CaptureStage(
            self._source, slots, spec=config.profile.dialogue_screen, panels=config.profile.panels,
            auto=settings.auto.enabled, observers=observers,
        )
        client = OpenAICompatibleClient(config.endpoint)
        self._worker = TranslationWorker(
            config=config,
            slots=slots,
            client=client,
            keeper=RecordKeeper(records, TextFiles(root / "data")),
            display=self._display,
            last=last,
            can_connect=can_connect,
            on_failed=self._stage.notify_failed,
            use_endpoint=client.reconfigure,
        )
        self._pipeline = TranslationPipeline(
            self._stage,
            self._worker,
            slots,
            reloader=ConfigReloader(config, store, secrets, apply=self._apply_config, report=self._show_config_errors),
            wake_capture=self._source.wake,
            close_client=client.close,
        )
        self._hotkeys = HotkeyManager()
        self._control = ControlService(
            self._hotkeys, self._display, self._stage, last, auto=settings.auto.enabled
        )
        self._window_store = WindowStateStore(root / "data" / "window_state.json")
        keys = settings.hotkeys
        self.window = TranslationWindow(
            DisplayBoard(
                DisplayOptions(
                    lines=settings.display.lines,
                    font_size=settings.display.font_size,
                    always_on_top=settings.display.always_on_top,
                    show_source=settings.display.show_source,
                    external_server=not config.local,
                    base_url=settings.server.base_url,
                    hotkey=keys.translate_now.text,
                    improve_hotkey=keys.improve.text,
                    auto_hotkey=keys.toggle_auto.text,
                    source_hotkey=keys.toggle_source.text,
                    auto_enabled=settings.auto.enabled,
                )
            ),
            self._display,
            title=f"{config.profile.name} 번역",
            on_close=self._signal_stop,
        )

    # ------------------------------------------------------- 설정 즉시 적용

    def _apply_config(self, old: RuntimeConfig, new: RuntimeConfig) -> None:
        """바뀐 부분에만 알린다 (BR-U3-75). 설정 감시 스레드에서 불린다."""
        before, after = old.settings, new.settings
        if new.api_key != old.api_key:
            add_secret(new.api_key)
        if not new.local and (old.local or new.settings.server.base_url != old.settings.server.base_url):
            # 외부로 보내기 전에 표시부터 바꾼다 (PU3-SE2). 로컬로 돌아온 것은 번역 스레드가 바꾼 뒤 알린다
            log.warning(external_notice(after.server.base_url))
            self._display.update_options(external_server=True, base_url=after.server.base_url)
        elif new.local and old.local and after.server.base_url != before.server.base_url:
            self._display.update_options(base_url=after.server.base_url)
        self._worker.configure(new)

        spec, target = new.profile.dialogue_screen, new.profile.capture_target
        recapture = target != old.profile.capture_target or after.capture != before.capture
        panels = new.profile.panels
        if spec != old.profile.dialogue_screen or panels != old.profile.panels or recapture:
            self._stage.configure(
                spec=spec if spec != old.profile.dialogue_screen else None,
                panels=panels if panels != old.profile.panels else None,
                recapture=(
                    lambda: self._source.retarget(
                        find=_finder(target),
                        monitor=target.monitor,
                        base_size=target.base_size,
                        interval_s=after.capture.interval_s,
                    )
                )
                if recapture
                else None,
            )
        if after.hotkeys != before.hotkeys:
            self._control.change_hotkeys(after.hotkeys)
        # 단축키로 바꾼 상태를 되돌리지 않도록 파일의 값이 바뀐 항목만 알린다 (BR-U3-76)
        if after.auto.enabled != before.auto.enabled:
            self._control.set_auto(after.auto.enabled)
        changed = {
            f.name: value
            for f in fields(after.display)
            if (value := getattr(after.display, f.name)) != getattr(before.display, f.name)
        }
        if changed:
            self._display.update_options(**changed)

    def _show_config_errors(self, issues: list[ConfigIssue]) -> None:
        text = ""
        if issues:
            first, name = issues[0], Path(issues[0].file).name
            text = f"{name} 의 {first.item}" if first.item else f"{name}: {first.reason}"
            text += f" 외 {len(issues) - 1}건" if len(issues) > 1 else ""
        self._display.show_status(StatusKind.CONFIG_ERROR, bool(issues), detail=text)

    def run(self, qt: QApplication) -> int:
        self.window.place(self._window_store.load())
        self.window.show()
        self._control.start(self._settings.hotkeys)
        self._pipeline.start()
        try:
            return qt.exec()
        finally:
            self._signal_stop()
            run_steps(
                [
                    ("단축키 스레드", lambda: self._hotkeys.join(0.5)),
                    ("캡처 · 번역 · 설정 감시 스레드", lambda: self._pipeline.join(JOIN_S - 0.5)),
                ]
            )

    def _signal_stop(self) -> None:
        """모두에게 멈추라고 알리고 창 위치를 저장한다. 기다리지 않는다."""
        if self._stopped:
            return
        self._stopped = True
        state = self.window.current_state()
        run_steps(
            [
                ("캡처 · 번역 정지", self._pipeline.signal_stop),
                ("단축키 해제", self._hotkeys.signal_stop),
                ("창 위치 저장", lambda: self._window_store.save(state)),
            ]
        )


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="게임 화면을 한국어로 번역해 옆 창에 보여 줍니다")
    parser.add_argument("--profile", help="게임 프로필 이름 (profiles/ 아래 폴더 이름, 예: sdr2)")
    return parser.parse_args(argv)


def launch(
    profile_name: str | None,
    *,
    root: Path = ROOT,
    observers: Callable[[Settings, Profile], tuple[CaptureObserver, ...]] = lambda settings, profile: (),
) -> int:
    """설정을 읽고 앱을 실행한다. 돌려주는 값은 종료 코드."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # 콘솔이 표시하지 못하는 글자 때문에 멈추지 않게

    instance = SingleInstance()
    if not instance.acquire():
        print("이미 실행 중입니다. 번역 창 또는 녹화 도구를 닫고 다시 실행해 주세요", file=sys.stderr)
        return EXIT_ALREADY_RUNNING
    try:
        store = ConfigStore(root / "config" / "settings.yaml", root / "profiles")
        secrets = SecretResolver(root / "config" / "secrets.yaml")
        try:
            settings, profile = store.load(profile_name)
            assert profile_name is not None
            glossary, glossary_notice = open_glossary(root / "profiles" / profile_name, profile.glossary_path)
            api_key = secrets.resolve(base_url=settings.server.base_url, api_key_env=settings.server.api_key_env)
        except ConfigError as exc:
            print(f"설정에 잘못된 항목이 있습니다\n{exc}", file=sys.stderr)
            return EXIT_CONFIG
        except (ProfileNotFound, MissingApiKey) as exc:
            print(exc, file=sys.stderr)
            return EXIT_CONFIG
        config = RuntimeConfig(profile_name, settings, profile, glossary, api_key)
        if too_long := glossary_too_long(config):
            print(too_long, file=sys.stderr)
            return EXIT_CONFIG

        setup_logging(root / "data" / "logs", secrets=[api_key])
        records = TranslationStore(root / "data" / "translations.db")
        if not records.open() and not records.notices:
            print("번역 기록을 열 수 없어 저장된 번역 없이 시작합니다. 번역할 때마다 다시 시도합니다 (자세한 내용은 로그)")
        for notice in (*store.notices, glossary_notice, *records.notices):
            print(notice)
        if not profile.dialogue_screen.can_compare_speaker:
            print("프로필에 이름 위치 (speaker_box, speaker_line) 가 없어 저장된 번역을 다시 쓰지 않습니다")
        if not is_local_url(settings.server.base_url):
            print(external_notice(settings.server.base_url))
        if settings.auto.enabled:
            print("자동 번역을 시험 중인 규칙으로 실행합니다. 대사를 놓치거나 두 번 번역할 수 있습니다")

        qt = QApplication.instance() or QApplication(sys.argv[:1])
        app = App(config, store, secrets, records, root=root, observers=observers(settings, profile))
        signal.signal(signal.SIGINT, lambda *_: app.window.close())  # 콘솔에서 Ctrl+C
        log.info("시작: 프로필 %s, 서버 %s, 모델 %s", profile_name, settings.server.base_url, settings.server.model)
        keys = settings.hotkeys
        print(
            f"번역 창을 엽니다. {keys.translate_now.text}: 지금 화면 번역, {keys.improve.text}: 고쳐서 다시 번역, "
            f"{keys.toggle_auto.text}: 자동 번역 켜기 · 끄기, {keys.toggle_source.text}: 원문 보기\n"
            f"끝내려면 번역 창을 닫으세요. 로그: {root / 'data' / 'logs' / 'app.log'}",
            flush=True,
        )
        code = app.run(qt)
        log.info("종료")
        return code
    finally:
        close_logging()
        instance.release()


def main(argv: Sequence[str] | None = None) -> int:
    return launch(parse_args(argv).profile)
