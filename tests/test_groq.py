"""Tests for GroqClient (require GROQ_API_KEY env var for live tests)."""

import os
import struct
import asyncio
import pytest
from freeflow.groq_client import (
    GroqClient,
    EmptyTranscriptError,
    _is_hallucination,
    _build_system_prompt,
    _sanitize_cleanup,
    DEFAULT_SYSTEM_PROMPT,
)


def _make_silent_wav(duration_s: float = 1.0, sample_rate: int = 16000) -> bytes:
    num_samples = int(sample_rate * duration_s)
    data = b"\x00\x00" * num_samples
    data_size = len(data)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + data_size, b"WAVE",
        b"fmt ", 16, 1, 1,
        sample_rate, sample_rate * 2, 2, 16,
        b"data", data_size,
    )
    return header + data


SILENT_WAV = _make_silent_wav()


# ---------------------------------------------------------------------------
# Unit tests (no API key needed)
# ---------------------------------------------------------------------------

def test_hallucination_filtered_when_no_speech_high():
    data = {"segments": [{"no_speech_prob": 0.95}]}
    assert _is_hallucination("thank you", data) is True


def test_hallucination_not_filtered_when_no_speech_low():
    data = {"segments": [{"no_speech_prob": 0.01}]}
    assert _is_hallucination("thank you", data) is False


def test_hallucination_not_filtered_for_normal_speech():
    data = {"segments": [{"no_speech_prob": 0.95}]}
    assert _is_hallucination("I need to finish the report by Friday", data) is False


def test_build_system_prompt_appends_vocabulary():
    prompt = _build_system_prompt(DEFAULT_SYSTEM_PROMPT, ["PyQt6", "FreeFlow"], "")
    assert "PyQt6" in prompt
    assert "FreeFlow" in prompt


def test_build_system_prompt_appends_output_language():
    prompt = _build_system_prompt(DEFAULT_SYSTEM_PROMPT, [], "Spanish")
    assert "Spanish" in prompt


def test_sanitize_cleanup_strips_outer_quotes():
    assert _sanitize_cleanup('"Hello world"') == "Hello world"


def test_sanitize_cleanup_passes_normal_text():
    assert _sanitize_cleanup("Hello world") == "Hello world"


# ---------------------------------------------------------------------------
# Live tests (require GROQ_API_KEY)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
async def test_transcribe_silence():
    client = GroqClient(api_key=os.environ["GROQ_API_KEY"])
    result = await client.transcribe(SILENT_WAV)
    assert isinstance(result, str)


@pytest.mark.asyncio
@pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
async def test_transcribe_returns_string():
    client = GroqClient(api_key=os.environ["GROQ_API_KEY"])
    result = await client.transcribe(SILENT_WAV)
    assert isinstance(result, str)


@pytest.mark.asyncio
@pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
async def test_cleanup_empty_raises():
    client = GroqClient(api_key=os.environ["GROQ_API_KEY"])
    with pytest.raises(EmptyTranscriptError):
        await client.cleanup("")


@pytest.mark.asyncio
@pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
async def test_infer_context_text_only():
    """infer_context with no screenshot returns a non-empty string."""
    client = GroqClient(api_key=os.environ["GROQ_API_KEY"])
    result = await client.infer_context(
        app_name="Notepad",
        window_title="Draft email - Notepad",
        selected_text=None,
        screenshot_data_url=None,
    )
    assert isinstance(result, str)
    assert len(result) > 10


@pytest.mark.asyncio
@pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
async def test_infer_context_fallback_on_no_key():
    """infer_context falls back to metadata string when API key is empty."""
    client = GroqClient(api_key="")
    result = await client.infer_context(
        app_name="Gmail",
        window_title="Re: Meeting tomorrow",
        screenshot_data_url=None,
    )
    # Should return the plain metadata fallback, not raise
    assert isinstance(result, str)
    assert "Gmail" in result or "Meeting" in result or result == ""
