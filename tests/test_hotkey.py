"""Tests for HotkeyService."""

import threading
import time
import pytest
from freeflow.hotkey_service import HotkeyService


def test_callbacks_registered():
    svc = HotkeyService()
    svc.on_hold_start(lambda: None)
    svc.on_hold_end(lambda: None)
    svc.on_toggle(lambda: None)
    assert svc._hold_start_cb is not None
    assert svc._hold_end_cb is not None
    assert svc._toggle_cb is not None


def test_reload_sets_keys():
    svc = HotkeyService()
    svc.reload(hold_key="f9", toggle_key="f10")
    assert svc._hold_key == "f9"
    assert svc._toggle_key == "f10"
    svc.stop()


def test_stop_clears_hooks():
    svc = HotkeyService()
    svc.reload(hold_key="f9")
    svc.stop()
    assert svc._hooks == []


def test_hold_press_fires_start_callback():
    """Directly call the internal press handler and verify callback fires."""
    svc = HotkeyService()
    fired = []
    svc.on_hold_start(lambda: fired.append("start"))

    svc._on_hold_press(None)
    assert fired == ["start"]
    assert svc._hold_active is True


def test_hold_release_fires_end_callback():
    svc = HotkeyService()
    ends = []
    svc.on_hold_end(lambda: ends.append("end"))
    svc._hold_active = True

    svc._on_hold_release(None)
    assert ends == ["end"]
    assert svc._hold_active is False


def test_hold_press_idempotent():
    """Pressing again while already active should not re-fire callback."""
    svc = HotkeyService()
    fired = []
    svc.on_hold_start(lambda: fired.append(1))
    svc._on_hold_press(None)
    svc._on_hold_press(None)  # second press while active
    assert len(fired) == 1


def test_toggle_press_fires_toggle_callback():
    svc = HotkeyService()
    calls = []
    svc.on_toggle(lambda: calls.append(1))

    svc._on_toggle_press(None)   # start
    assert len(calls) == 1
    assert svc._toggle_active is True

    svc._on_toggle_press(None)   # stop
    assert len(calls) == 2
    assert svc._toggle_active is False


def test_latch_from_hold_to_toggle():
    """During hold mode, triggering toggle should latch into toggle without stopping."""
    svc = HotkeyService()
    hold_ends = []
    toggles = []
    svc.on_hold_end(lambda: hold_ends.append(1))
    svc.on_toggle(lambda: toggles.append(1))

    svc._on_hold_press(None)
    assert svc._hold_active is True

    # Toggle pressed during hold — latches, does NOT call toggle callback
    svc._on_toggle_press(None)
    assert svc._toggle_active is True
    assert svc._hold_active is False
    assert hold_ends == []  # hold_end callback must NOT fire
    assert toggles == []   # toggle callback must NOT fire (already recording)


def test_reload_clears_state():
    svc = HotkeyService()
    svc._hold_active = True
    svc._toggle_active = True
    svc.reload(hold_key="f9")
    assert svc._hold_active is False
    assert svc._toggle_active is False
    svc.stop()
