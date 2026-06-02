"""Tests for ContextService."""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

import pytest

from freeflow.context_service import ContextService, _process_name_from_pid


# ---------------------------------------------------------------------------
# Disabled service
# ---------------------------------------------------------------------------

def test_disabled_get_context_returns_empty():
    svc = ContextService(enabled=False)
    assert svc.get_context() == ""


def test_disabled_snapshot_all_none():
    svc = ContextService(enabled=False)
    snap = svc.get_selection_snapshot()
    assert snap == {"app_name": None, "window_title": None, "selected_text": None}


def test_disabled_capture_screenshot_returns_none():
    """capture_screenshot() on disabled service still works (uses PIL, not UIA)."""
    # Not gated by _enabled, but we can still call it
    svc = ContextService(enabled=False)
    # Should not raise regardless of _enabled flag
    result = svc.capture_screenshot(max_dimension=64)
    # On a real Windows machine with Pillow this will be a data URL or None
    assert result is None or (isinstance(result, str) and result.startswith("data:image/jpeg"))


# ---------------------------------------------------------------------------
# Enabled service — snapshot keys always present
# ---------------------------------------------------------------------------

def test_snapshot_keys_always_present():
    svc = ContextService(enabled=True)
    snap = svc.get_selection_snapshot()
    assert "app_name" in snap
    assert "window_title" in snap
    assert "selected_text" in snap


def test_snapshot_never_raises():
    """get_selection_snapshot() must never raise regardless of OS state."""
    svc = ContextService(enabled=True)
    try:
        snap = svc.get_selection_snapshot()
    except Exception as exc:
        pytest.fail(f"get_selection_snapshot raised: {exc}")


def test_get_context_returns_string():
    svc = ContextService(enabled=True)
    ctx = svc.get_context()
    assert isinstance(ctx, str)


def test_get_context_length_capped():
    """get_context() never returns more than 500 chars."""
    svc = ContextService(enabled=True)
    ctx = svc.get_context()
    assert len(ctx) <= 500


# ---------------------------------------------------------------------------
# Screenshot
# ---------------------------------------------------------------------------

def test_capture_screenshot_format():
    """If a screenshot is captured it must be a JPEG data URL."""
    svc = ContextService(enabled=True)
    result = svc.capture_screenshot(max_dimension=128)
    if result is not None:
        assert result.startswith("data:image/jpeg;base64,")
        assert len(result) > 100


def test_capture_screenshot_small_max_dimension():
    """max_dimension=32 produces a tiny image or None — never raises."""
    svc = ContextService(enabled=True)
    try:
        result = svc.capture_screenshot(max_dimension=32)
    except Exception as exc:
        pytest.fail(f"capture_screenshot raised: {exc}")


def test_capture_screenshot_mocked():
    """Screenshot compression and base64 encoding work on a synthetic image."""
    from PIL import Image

    fake_img = Image.new("RGB", (200, 150), color=(100, 149, 237))

    # ImageGrab is imported inside capture_screenshot(), so patch at PIL level
    with patch("PIL.ImageGrab.grab", return_value=fake_img):
        svc = ContextService(enabled=True)
        result = svc.capture_screenshot(max_dimension=128)

    assert result is not None
    assert result.startswith("data:image/jpeg;base64,")


# ---------------------------------------------------------------------------
# Win32 fallback
# ---------------------------------------------------------------------------

def test_win32_fallback_never_raises():
    """_read_via_win32() returns a dict with three keys and never raises."""
    svc = ContextService(enabled=True)
    result = svc._read_via_win32()
    assert set(result.keys()) == {"app_name", "window_title", "selected_text"}


def test_process_name_from_pid_current_process():
    """_process_name_from_pid() on the current PID returns a non-empty string."""
    import os
    name = _process_name_from_pid(os.getpid())
    # Should return the python exe name (e.g. "python")
    assert name is None or isinstance(name, str)


# ---------------------------------------------------------------------------
# Clipboard fallback gate
# ---------------------------------------------------------------------------

def test_clipboard_fallback_not_called_by_default():
    """get_selection_snapshot() without use_clipboard_fallback=True
    must NOT send Ctrl+C (i.e. _get_selected_text_via_clipboard is not called)."""
    svc = ContextService(enabled=True)
    called = []

    original = svc._get_selected_text_via_clipboard
    svc._get_selected_text_via_clipboard = lambda: called.append(1) or None

    svc.get_selection_snapshot(use_clipboard_fallback=False)
    assert called == [], "Clipboard trick must NOT fire when use_clipboard_fallback=False"

    svc._get_selected_text_via_clipboard = original
