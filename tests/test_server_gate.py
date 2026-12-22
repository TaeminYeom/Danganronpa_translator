"""ServerGate 시험 (PU1-R3): 5초 · 30초 경계."""

from __future__ import annotations

from screen_translator.pipeline.server_gate import Action, ServerGate
from tests.fakes import FakeClock


def test_local_prepares_first_then_translates():
    gate = ServerGate(local=True, clock=FakeClock())
    assert gate.next_action() is Action.PREPARE
    gate.prepared()
    assert gate.next_action() is Action.TRANSLATE


def test_checks_every_5_seconds_until_reachable():
    clock = FakeClock()
    gate = ServerGate(local=True, clock=clock)
    gate.prepare_failed(connected=False)
    for _ in range(3):
        clock.advance(4.9)
        assert gate.next_action() is Action.WAIT
        clock.advance(0.2)
        assert gate.next_action() is Action.CHECK
        gate.checked(False)
    clock.advance(5)
    gate.checked(True)
    assert gate.next_action() is Action.PREPARE


def test_connected_but_failed_waits_30_seconds():
    clock = FakeClock()
    gate = ServerGate(local=True, clock=clock)
    gate.prepare_failed(connected=True)
    clock.advance(29)
    assert gate.next_action() is Action.WAIT
    clock.advance(1.1)
    assert gate.next_action() is Action.CHECK


def test_translation_failure_checks_at_once_and_hotkey_skips_waiting():
    clock = FakeClock()
    gate = ServerGate(local=True, clock=clock)
    gate.prepared()
    gate.server_failed()
    assert gate.next_action() is Action.CHECK
    gate.checked(False)
    assert gate.next_action() is Action.WAIT
    gate.hurry()
    assert gate.next_action() is Action.CHECK


def test_remote_server_never_prepares_or_checks():
    gate = ServerGate(local=False, clock=FakeClock())
    assert gate.next_action() is Action.TRANSLATE
    gate.server_failed()
    assert gate.next_action() is Action.TRANSLATE
