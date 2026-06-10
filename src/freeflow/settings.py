"""Settings — load/save JSON config from %APPDATA%/freeflow/settings.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

import platformdirs


def _config_path() -> Path:
    data_dir = Path(platformdirs.user_data_dir("freeflow", appauthor=False))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "settings.json"


@dataclass
class Settings:
    # API
    api_key: str = ""
    api_base_url: str = "https://api.groq.com/openai/v1"
    transcription_api_url: str = ""
    transcription_api_key: str = ""

    # Models
    transcription_model: str = "whisper-large-v3"
    post_processing_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    post_processing_fallback_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    context_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    realtime_streaming_model: str = ""

    # Shortcuts (keyboard library key names)
    hold_shortcut: str = "right ctrl"
    toggle_shortcut: str = ""
    copy_again_shortcut: str = ""
    ai_shortcut: str = ""

    # Language
    transcription_language: str = ""
    output_language: str = ""

    # Behaviour
    context_enabled: bool = True
    preserve_clipboard: bool = True
    press_enter_voice_command: bool = True
    shortcut_start_delay_ms: int = 0
    transcription_timeout: float = 180.0
    post_processing_timeout: float = 180.0
    context_timeout: float = 180.0
    dictation_audio_interruption: bool = False
    alert_sounds_enabled: bool = True
    sound_volume: float = 1.0

    # Edit Mode (command mode)
    command_mode_enabled: bool = False
    command_mode_style: str = "automatic"       # "automatic" | "manual"
    command_mode_manual_modifier: str = "ctrl"  # "ctrl" | "alt" | "shift"

    # Realtime streaming
    realtime_streaming_enabled: bool = False

    # Prompts
    custom_system_prompt: str = ""
    custom_context_prompt: str = ""
    custom_vocabulary: str = ""

    # Misc
    selected_microphone: str = "default"
    context_screenshot_max_dimension: int = 1024
    has_completed_setup: bool = False
    launch_at_login: bool = False

    # Voice macros: list of {"command": str, "payload": str}
    voice_macros: list[dict] = field(default_factory=list)

    # Transcript history: most recent first, capped at transcript_history_limit
    transcript_history: list[str] = field(default_factory=list)
    transcript_history_limit: int = 10

    @classmethod
    def load(cls) -> "Settings":
        path = _config_path()
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            valid = {f: data[f] for f in cls.__dataclass_fields__ if f in data}
            return cls(**valid)
        except Exception:
            return cls()

    def save(self) -> None:
        path = _config_path()
        path.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
