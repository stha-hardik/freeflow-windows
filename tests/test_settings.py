"""Tests for Settings load/save round-trip."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from freeflow.settings import Settings


# ---------------------------------------------------------------------------
# Unit tests — no I/O
# ---------------------------------------------------------------------------

def test_settings_defaults():
    """Default Settings object has expected values."""
    s = Settings()
    assert s.api_key == ""
    assert s.hold_shortcut == "right ctrl"
    assert s.context_enabled is True
    assert s.alert_sounds_enabled is True
    assert s.transcription_model == "whisper-large-v3"
    assert s.has_completed_setup is False


def test_settings_field_assignment():
    """Settings fields can be written."""
    s = Settings()
    s.api_key = "sk-test-key"
    s.hold_shortcut = "f9"
    s.context_enabled = False
    assert s.api_key == "sk-test-key"
    assert s.hold_shortcut == "f9"
    assert s.context_enabled is False


def test_settings_voice_macros_default_empty():
    s = Settings()
    assert s.voice_macros == []


def test_settings_timeouts_above_20():
    """Timeouts can hold values above 20 (no artificial cap)."""
    s = Settings()
    s.transcription_timeout = 120.0
    s.post_processing_timeout = 9999.0
    s.context_timeout = 300.0
    assert s.transcription_timeout == 120.0
    assert s.post_processing_timeout == 9999.0
    assert s.context_timeout == 300.0


# ---------------------------------------------------------------------------
# Persistence round-trip
# ---------------------------------------------------------------------------

def _tmp_path() -> Path:
    """Return a fresh temp file path (file does not exist yet)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    p = Path(tmp.name)
    p.unlink()   # remove so Settings.load() sees a missing file
    return p


def test_settings_persist_round_trip():
    """save() + load() returns identical values."""
    p = _tmp_path()
    with patch("freeflow.settings._config_path", return_value=p):
        original = Settings(
            api_key="gsk_test",
            hold_shortcut="f8",
            context_enabled=False,
            transcription_model="whisper-large-v3-turbo",
            transcription_timeout=90.0,
            post_processing_timeout=60.0,
            alert_sounds_enabled=False,
            has_completed_setup=True,
            voice_macros=[{"command": "hello", "payload": "Hello, world!"}],
        )
        original.save()

        loaded = Settings.load()

    assert loaded.api_key == "gsk_test"
    assert loaded.hold_shortcut == "f8"
    assert loaded.context_enabled is False
    assert loaded.transcription_model == "whisper-large-v3-turbo"
    assert loaded.transcription_timeout == 90.0
    assert loaded.post_processing_timeout == 60.0
    assert loaded.alert_sounds_enabled is False
    assert loaded.has_completed_setup is True
    assert loaded.voice_macros == [{"command": "hello", "payload": "Hello, world!"}]


def test_settings_load_missing_file_returns_defaults():
    """load() on a missing file returns default Settings."""
    p = _tmp_path()   # file does not exist
    with patch("freeflow.settings._config_path", return_value=p):
        s = Settings.load()
    assert s.api_key == ""
    assert s.hold_shortcut == "right ctrl"


def test_settings_load_corrupt_file_returns_defaults():
    """load() on a corrupt JSON file returns default Settings."""
    p = _tmp_path()
    p.write_text("not valid json{{{", encoding="utf-8")
    with patch("freeflow.settings._config_path", return_value=p):
        s = Settings.load()
    assert s.api_key == ""


def test_settings_load_partial_json_merges_defaults():
    """load() with only some fields present fills the rest with defaults."""
    p = _tmp_path()
    p.write_text(json.dumps({"api_key": "partial-key"}), encoding="utf-8")
    with patch("freeflow.settings._config_path", return_value=p):
        s = Settings.load()
    assert s.api_key == "partial-key"
    assert s.hold_shortcut == "right ctrl"   # default
    assert s.context_enabled is True          # default


def test_settings_save_creates_valid_json():
    """save() writes valid JSON that can be parsed."""
    p = _tmp_path()
    with patch("freeflow.settings._config_path", return_value=p):
        s = Settings(api_key="json-test")
        s.save()
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["api_key"] == "json-test"


def test_settings_persist_all_timeout_values():
    """Timeout values above 9999 survive a save/load cycle."""
    p = _tmp_path()
    with patch("freeflow.settings._config_path", return_value=p):
        s = Settings(
            transcription_timeout=9999.0,
            post_processing_timeout=9999.0,
            context_timeout=9999.0,
        )
        s.save()
        loaded = Settings.load()
    assert loaded.transcription_timeout == 9999.0
    assert loaded.post_processing_timeout == 9999.0
    assert loaded.context_timeout == 9999.0
