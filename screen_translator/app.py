"""S4 AppBootstrap: 설정 읽기 → 구성 → 실행 → 종료 (흐름 1, PU1-R7)."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
from pathlib import Path
from typing import Callable, Sequence

from PIL import Image  # noqa: F401  (번역 스레드의 첫 사용이 늦지 않게 미리 불러옴)
from PySide6.QtWidgets import QApplication

from screen_translator.capture.source import LatestFrame
from screen_translator.capture.supervisor import CaptureSupervisor
from screen_translator.capture.window_capturer import WindowCapturer
from screen_translator.capture.window_finder import find_window
from screen_translator.config.models import Profile, Settings
from screen_translator.config.secrets import MissingApiKey, SecretResolver, is_local_url
from screen_translator.config.store import ConfigError, ConfigStore, ProfileNotFound
from screen_translator.control.hotkeys import HotkeyManager
from screen_translator.control.service import ControlService
from screen_translator.display.board import DisplayBoard, DisplayOptions
from screen_translator.display.messages import DisplayQueue, StatusKind
from screen_translator.display.window import TranslationWindow
from screen_translator.display.window_state import WindowStateStore
from screen_translator.handlers.dialogue import DialogueHandler
from screen_translator.handlers.registry import HandlerRegistry
from screen_translator.logs import close_logging, setup_logging
from screen_translator.pipeline.capture_stage import CaptureObserver, CaptureStage
from screen_translator.pipeline.pipeline import TranslationPipeline
from screen_translator.pipeline.server_gate import ServerGate
from screen_translator.pipeline.slots import JobSlots
from screen_translator.pipeline.worker import TranslationWorker
from screen_translator.single_instance import SingleInstance
from screen_translator.translation.model_client import (
    EndpointConfig,
    GenerationOptions,
    OpenAICompatibleClient,
    can_connect,
)

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
JOIN_S = 2.5  # 종료할 때 모든 스레드를 합쳐 기다리는 시간

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_ALREADY_RUNNING = 3


def run_steps(steps: Sequence[tuple[str, Callable[[], object]]]) -> None:
    """종료 단계를 차례로 한다. 하나가 실패해도 다음을 진행한다."""
    for name, step in steps:
        try:
            step()
        except Exception:
            log.exception("종료 단계 실패: %s", name)


class App:
    """구성 요소를 만들어 연결한다. 녹화 도구도 observers 를 넣어 이것을 그대로 쓴다."""

    def __init__(
        self,
        settings: Settings,
        profile: Profile,
        api_key: str,
        *,
        root: Path = ROOT,
        observers: tuple[CaptureObserver, ...] = (),
    ) -> None:
        server, target = settings.server, profile.capture_target
        local = is_local_url(server.base_url)
        self._settings = settings
        self._display = DisplayQueue()
        self._stopped = False

        frames = LatestFrame()
        capturer = WindowCapturer(frames, base_size=target.base_size, interval_s=settings.capture.interval_s)
        process_name = target.process_name
        source = CaptureSupervisor(
            frames,
            capturer,
            find=(lambda: find_window(process_name)) if process_name and target.kind == "window" else None,
            monitor=target.monitor,
            on_searching=lambda active: self._display.show_status(StatusKind.SEARCHING_WINDOW, active),
            on_stalled=lambda active: self._display.show_status(StatusKind.CAPTURE_ERROR, active),
            on_opened=lambda: stage.reset_detection(),
        )

        slots = JobSlots()
        stage = CaptureStage(
            source, slots, auto=profile.dialogue_screen if settings.auto.enabled else None, observers=observers
        )
        registry = HandlerRegistry()
        registry.register(
            DialogueHandler(profile.translate_region, profile.scale, instruction=profile.instruction)
        )
        client = OpenAICompatibleClient(
            EndpointConfig(
                base_url=server.base_url,
                model=server.model,
                api_key=api_key,
                connect_timeout_s=server.connect_timeout_s,
                timeout_s=server.timeout_s,
            )
        )
        worker = TranslationWorker(
            slots=slots,
            registry=registry,
            client=client,
            options=GenerationOptions(
                max_tokens=settings.generation.max_tokens,
                temperature=settings.generation.temperature,
                reasoning_effort=settings.generation.reasoning_effort,
            ),
            gate=ServerGate(local=local),
            display=self._display,
            can_connect=lambda: can_connect(server.base_url),
            on_failed=stage.notify_failed,
            base_size=target.base_size,
            timeout_s=server.timeout_s,
            prepare_timeout_s=server.prepare_timeout_s,
        )
        self._pipeline = TranslationPipeline(
            stage, worker, slots, wake_capture=source.wake, close_client=client.close
        )
        self._hotkeys = HotkeyManager()
        self._control = ControlService(self._hotkeys, self._display, stage.request_manual)
        self._window_store = WindowStateStore(root / "data" / "window_state.json")
        self.window = TranslationWindow(
            DisplayBoard(
                DisplayOptions(
                    lines=settings.display.lines,
                    font_size=settings.display.font_size,
                    always_on_top=settings.display.always_on_top,
                    show_source=settings.display.show_source,
                    external_server=not local,
                    base_url=server.base_url,
                    hotkey=settings.hotkeys.translate_now.text,
                    auto_enabled=settings.auto.enabled,
                )
            ),
            self._display,
            title=f"{profile.name} 번역",
            on_close=self._signal_stop,
        )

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
                    ("캡처 · 번역 스레드", lambda: self._pipeline.join(JOIN_S - 0.5)),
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
        try:
            settings, profile = store.load(profile_name)
            api_key = SecretResolver(root / "config" / "secrets.yaml").resolve(
                base_url=settings.server.base_url, api_key_env=settings.server.api_key_env
            )
        except ConfigError as exc:
            print(f"설정에 잘못된 항목이 있습니다\n{exc}", file=sys.stderr)
            return EXIT_CONFIG
        except (ProfileNotFound, MissingApiKey) as exc:
            print(exc, file=sys.stderr)
            return EXIT_CONFIG

        setup_logging(root / "data" / "logs", secrets=[api_key])
        for notice in store.notices:
            print(notice)
        if not is_local_url(settings.server.base_url):
            print(f"외부 서버 ({settings.server.base_url}) 를 사용합니다. 화면 이미지와 대사가 외부로 전송됩니다")
        if settings.auto.enabled:
            print("자동 번역을 시험 중인 규칙으로 실행합니다. 대사를 놓치거나 두 번 번역할 수 있습니다")

        qt = QApplication.instance() or QApplication(sys.argv[:1])
        app = App(settings, profile, api_key, root=root, observers=observers(settings, profile))
        signal.signal(signal.SIGINT, lambda *_: app.window.close())  # 콘솔에서 Ctrl+C
        log.info("시작: 프로필 %s, 서버 %s, 모델 %s", profile_name, settings.server.base_url, settings.server.model)
        print(
            f"번역 창을 엽니다. {settings.hotkeys.translate_now.text} 를 누르면 지금 화면을 번역합니다\n"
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
