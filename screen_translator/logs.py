"""오류 로그 (BR-U1-46, PU1-R5, R6, SE2, SE3).

- `data/logs/app.log`, 파일 하나 5MB, 최근 5개
- 이어지는 같은 오류 (`extra={"repeat_key": ...}`) 는 처음 1건 뒤로 1분마다 횟수만 남긴다
- API 키와 같은 글자는 쓰기 직전에 가린다. 화면 이미지는 어디에서도 넘기지 않는다
- 파일에 쓸 수 없으면 콘솔에 한 번 알리고 프로그램은 계속 동작한다
"""

from __future__ import annotations

import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable, Iterable

from screen_translator.config.secrets import PLACEHOLDER_KEY, mask

LOGGER_NAME = "screen_translator"
MAX_BYTES = 5 * 1024 * 1024
FILES = 5
REPEAT_S = 60.0


class RepeatFilter(logging.Filter):
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self._clock = clock
        self._seen: dict[str, tuple[float, int]] = {}  # 키 → (마지막으로 쓴 시각, 그 뒤 건너뛴 수)

    def filter(self, record: logging.LogRecord) -> bool:
        key = getattr(record, "repeat_key", None)
        if key is None:
            return True
        now = self._clock()
        written, skipped = self._seen.get(key, (None, 0))
        if written is not None and now - written < REPEAT_S:
            self._seen[key] = (written, skipped + 1)
            return False
        self._seen[key] = (now, 0)
        if skipped:
            record.msg = f"{record.getMessage()} (그사이 같은 오류 {skipped}번 더)"
            record.args = None
        return True


class MaskingFormatter(logging.Formatter):
    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__("%(asctime)s %(levelname)s %(threadName)s %(message)s")
        self._secrets: tuple[str, ...] = ()
        for secret in secrets:
            self.add(secret)

    def add(self, secret: str) -> None:
        if secret and secret != PLACEHOLDER_KEY and secret not in self._secrets:
            self._secrets = (*self._secrets, secret)

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        for secret in self._secrets:
            text = text.replace(secret, mask(secret))
        return text


class SafeFileHandler(RotatingFileHandler):
    _told = False

    def handleError(self, record: logging.LogRecord) -> None:
        if not self._told:
            self._told = True
            _tell(sys.exc_info()[1])


def _tell(reason: object) -> None:
    print(f"로그 파일에 쓸 수 없습니다. 번역은 계속됩니다: {reason}", file=sys.stderr)


def setup_logging(folder: Path = Path("data/logs"), secrets: Iterable[str] = ()) -> None:
    logger = logging.getLogger(LOGGER_NAME)
    close_logging()
    logger.setLevel(logging.INFO)
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        handler = SafeFileHandler(
            Path(folder) / "app.log", maxBytes=MAX_BYTES, backupCount=FILES - 1, encoding="utf-8"
        )
    except OSError as exc:
        _tell(exc)
        logger.addHandler(logging.NullHandler())
        return
    handler.addFilter(RepeatFilter())
    handler.setFormatter(MaskingFormatter(secrets))
    logger.addHandler(handler)


def add_secret(secret: str) -> None:
    """실행 중에 서버를 바꿈: 새 키도 로그에서 가린다. 연결을 바꾸기 전에 부른다 (PU3-SE1)."""
    for handler in logging.getLogger(LOGGER_NAME).handlers:
        if isinstance(handler.formatter, MaskingFormatter):
            handler.formatter.add(secret)


def close_logging() -> None:
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except (OSError, ValueError) as exc:  # 디스크 오류 등. 종료를 막지 않는다
            _tell(exc)
