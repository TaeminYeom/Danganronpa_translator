"""모델 서버 상태와 다음에 할 일 (PU1-R3, BR-U1-48). 스레드 · 통신 없이 상태만 계산한다."""

from __future__ import annotations

import time
from enum import Enum
from typing import Callable

CHECK_INTERVAL_S = 5.0
PREPARE_RETRY_S = 30.0


class Action(Enum):
    PREPARE = "prepare"  # 모델 준비 요청을 보낸다
    TRANSLATE = "translate"  # 대기 칸의 작업을 번역한다
    CHECK = "check"  # 서버에 접속되는지 본다
    WAIT = "wait"  # wait_s 만큼 기다린다


class ServerGate:
    """로컬 서버: 준비 중 → 준비됨 → (서버 오류) 끊김 → 준비 중 ... / 외부 서버: 항상 준비됨."""

    def __init__(self, *, local: bool, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self.reset(local=local)

    def reset(self, *, local: bool) -> None:
        """처음 상태로. 서버나 모델이 바뀌면 준비부터 다시 한다."""
        self._local = local
        self._action = Action.PREPARE if local else Action.TRANSLATE
        self._next_check = 0.0
        self.ready_since = self._clock()

    def warm_up(self) -> None:
        """요청의 앞부분이 바뀜: 서버가 준비된 상태면 준비 요청을 한 번 더 보낸다."""
        if self._local and self._action is Action.TRANSLATE:
            self._action = Action.PREPARE

    def next_action(self) -> Action:
        if self._action is Action.CHECK and self.wait_s > 0:
            return Action.WAIT
        return self._action

    @property
    def wait_s(self) -> float:
        return max(0.0, self._next_check - self._clock())

    def prepared(self) -> None:
        self._action = Action.TRANSLATE
        self.ready_since = self._clock()

    def prepare_failed(self, *, connected: bool) -> None:
        """connected: 접속은 됐는데 실패함 (예: 모델 없음). 자주 되풀이하지 않는다."""
        self._retry_after(PREPARE_RETRY_S if connected else CHECK_INTERVAL_S)

    def server_failed(self) -> None:
        """번역이 서버 오류로 끝남. 첫 확인은 바로 한다."""
        if self._local:
            self._retry_after(0.0)

    def checked(self, reachable: bool) -> None:
        if reachable:
            self._action = Action.PREPARE
        else:
            self._retry_after(CHECK_INTERVAL_S)

    def hurry(self) -> None:
        """단축키를 누름: 기다리지 않고 바로 확인한다."""
        self._next_check = self._clock()

    def _retry_after(self, seconds: float) -> None:
        self._action = Action.CHECK
        self._next_check = self._clock() + seconds
