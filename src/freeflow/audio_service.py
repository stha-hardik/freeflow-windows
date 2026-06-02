"""AudioService — records microphone to WAV bytes using sounddevice."""

from __future__ import annotations

import io
import threading
from typing import List

import numpy as np
import sounddevice as sd
import wave

SAMPLE_RATE = 16_000
CHANNELS = 1
DTYPE = "float32"
BLOCK_SIZE = 1024


class AudioServiceError(Exception):
    pass


class AudioService:
    """Records mic input at 16 kHz mono and returns WAV bytes on stop."""

    def __init__(self, device: str | int | None = None) -> None:
        self._device = device
        self._frames: List[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()
        self._recording = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start_recording(self) -> None:
        if self._recording:
            return
        self._frames = []
        self._recording = True
        try:
            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype=DTYPE,
                blocksize=BLOCK_SIZE,
                device=self._device,
                callback=self._callback,
            )
            self._stream.start()
        except sd.PortAudioError as exc:
            self._recording = False
            raise AudioServiceError(f"No microphone found: {exc}") from exc

    def stop_recording(self) -> bytes:
        if not self._recording:
            raise AudioServiceError("Not currently recording")
        self._recording = False
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        with self._lock:
            frames = list(self._frames)
        self._frames = []

        if not frames:
            raise AudioServiceError("No audio data captured")

        audio = np.concatenate(frames, axis=0).flatten()
        # Convert float32 → int16 for WAV
        audio_int16 = (audio * 32767).clip(-32768, 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(2)        # 16-bit = 2 bytes per sample
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(audio_int16.tobytes())
        return buf.getvalue()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _callback(
        self,
        indata: np.ndarray,
        frames: int,
        time,
        status: sd.CallbackFlags,
    ) -> None:
        if self._recording:
            with self._lock:
                self._frames.append(indata.copy())

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def available_devices() -> list[dict]:
        """Return a list of available input devices."""
        devices = sd.query_devices()
        return [
            {"index": i, "name": d["name"]}
            for i, d in enumerate(devices)
            if d["max_input_channels"] > 0
        ]
