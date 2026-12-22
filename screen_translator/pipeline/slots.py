"""번역 대기 칸: 수동 (수동 재번역 포함) 1건 + 자동 1건 (BR-U1-30 ~ 33, BR-U3-107). 버리는 규칙은 여기에만 둔다."""

from __future__ import annotations

import threading

from screen_translator.pipeline.jobs import TranslationJob, Trigger


class JobSlots:
    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._manual: TranslationJob | None = None
        self._auto: TranslationJob | None = None
        self._manual_puts = 0
        self._manual_seen = 0
        self._woken = False
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def waiting(self) -> bool:
        with self._changed:
            return self._manual is not None or self._auto is not None

    def drop_auto(self) -> TranslationJob | None:
        """기다리던 자동 작업을 버리고 돌려준다 (자동 번역을 끔)."""
        with self._changed:
            dropped, self._auto = self._auto, None
            return dropped

    def put(self, job: TranslationJob) -> list[TranslationJob]:
        """작업을 넣고, 밀려서 버려진 작업을 돌려준다."""
        with self._changed:
            if self._closed:
                return [job]
            dropped = []
            if job.trigger is not Trigger.AUTO:
                dropped.append(self._manual)
                self._manual = job
                self._manual_puts += 1
                # 수동 재번역은 이전 화면을 쓰므로 새 대사의 자동 작업을 밀어내지 않는다
                if job.trigger is Trigger.MANUAL and self._auto is not None and self._auto.frame.captured_at <= job.frame.captured_at:
                    dropped.append(self._auto)
                    self._auto = None
            else:
                dropped.append(self._auto)
                self._auto = job
            self._changed.notify_all()
            return [d for d in dropped if d is not None]

    def take(self, timeout_s: float) -> TranslationJob | None:
        """수동 → 자동 순으로 꺼낸다. 시간 안에 없거나 닫히거나 깨우면 None."""
        with self._changed:
            self._changed.wait_for(lambda: self._closed or self._woken or self._manual or self._auto, timeout_s)
            woken, self._woken = self._woken, False
            if self._closed or woken:
                return None
            self._manual_seen = self._manual_puts
            if self._manual is not None:
                job, self._manual = self._manual, None
            else:
                job, self._auto = self._auto, None
            return job

    def wake(self) -> None:
        """기다리는 번역 스레드를 깨워 바뀐 설정부터 적용하게 한다. 작업은 칸에 그대로 둔다."""
        with self._changed:
            self._woken = True
            self._changed.notify_all()

    def wait_manual(self, timeout_s: float) -> bool:
        """지난번 확인 뒤에 수동 작업이 새로 들어오면 True (작업은 칸에 그대로 둠)."""
        with self._changed:
            self._changed.wait_for(lambda: self._closed or self._manual_puts != self._manual_seen, timeout_s)
            arrived = self._manual_puts != self._manual_seen
            self._manual_seen = self._manual_puts
            return arrived and not self._closed

    def close(self) -> None:
        with self._changed:
            self._closed = True
            self._manual = self._auto = None
            self._changed.notify_all()
