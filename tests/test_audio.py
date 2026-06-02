"""Tests for AudioService."""

import time
import pytest
from freeflow.audio_service import AudioService


def test_record_2s_produces_wav():
    """Record 2 seconds and confirm output is a valid WAV >= 10 KB."""
    svc = AudioService()
    svc.start_recording()
    time.sleep(2)
    wav = svc.stop_recording()
    assert wav[:4] == b"RIFF", "Output is not a WAV file"
    assert len(wav) >= 10_000, f"WAV too small: {len(wav)} bytes"


def test_stop_without_start_raises():
    from freeflow.audio_service import AudioServiceError
    svc = AudioService()
    with pytest.raises(AudioServiceError):
        svc.stop_recording()


def test_available_devices_returns_list():
    devices = AudioService.available_devices()
    assert isinstance(devices, list)
