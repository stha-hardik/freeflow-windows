"""FreeFlowApp — central orchestrator connecting all services and UI."""

from __future__ import annotations

import asyncio
import ctypes
import logging
import re
import threading
import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from freeflow.audio_service import AudioService, AudioServiceError
from freeflow.context_service import ContextService
from freeflow.groq_client import EmptyTranscriptError, GroqClient
from freeflow.hotkey_service import HotkeyService
from freeflow.paste_service import PasteService
from freeflow.settings import Settings

logger = logging.getLogger(__name__)

# Matches "press enter" / "press return" at end of cleaned text (case-insensitive).
_PRESS_ENTER_RE = re.compile(
    r"[\s,.]*(press\s+(?:enter|return))[\s.]*$", re.IGNORECASE
)

# Matches generation-intent phrases at the start of a transcript.
# When detected, the transcript is routed to generate() instead of cleanup().
_INTENT_TRIGGER_RE = re.compile(
    r'^(?:'
    r'write(?:\s+me)?\s+(?:a|an|up|the)\s+'
    r'|draft(?:\s+me)?\s+(?:a|an)\s+'
    r'|compose(?:\s+me)?\s+(?:a|an)\s+'
    r'|create\s+(?:a|an)\s+'
    r'|make\s+(?:a|an)\s+'
    r'|summarize\b'
    r'|summarise\b'
    r'|translate\s+(?:this\s+)?(?:to|into)\s+'
    r'|turn\s+this\s+into\s+(?:a|an)\s+'
    r')',
    re.IGNORECASE,
)

# Windows MessageBeep sound IDs
_MB_ICONASTERISK = 0x00000040   # Information / Tink  → recording started
_MB_OK = 0x00000000              # Default beep        → success / paste done
_MB_ICONHAND = 0x00000010        # Error / Basso       → error

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QApplication


class _Signals(QObject):
    state_idle = pyqtSignal()
    state_recording = pyqtSignal(bool)   # is_command_mode
    state_ai_recording = pyqtSignal()
    state_processing = pyqtSignal()
    show_error = pyqtSignal(str)
    paste_text = pyqtSignal(str, bool)   # text, press_enter_after
    update_last_transcript = pyqtSignal(str)


class FreeFlowApp:
    """Coordinates all services and UI, replicating the original macOS FreeFlow."""

    def __init__(self, qt_app: "QApplication") -> None:
        self._qt_app = qt_app
        self.settings = Settings.load()

        self._signals = _Signals()
        self._audio = AudioService()
        self._hotkey = HotkeyService()
        self._paste = PasteService()
        self._context = ContextService(enabled=self.settings.context_enabled)

        self._is_recording = False
        self._is_command_mode = False
        self._is_ai_mode = False
        self._last_transcript = ""
        self._pending_selection: dict | None = None   # snapshot taken before start delay
        self._pipeline_lock = threading.Lock()

        self._tray: "SystemTrayIcon | None" = None
        self._settings_win: "SettingsWindow | None" = None
        self._overlay: "RecordingOverlay | None" = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        from freeflow.ui.tray import SystemTrayIcon
        from freeflow.ui.settings_window import SettingsWindow
        from freeflow.ui.overlay import RecordingOverlay

        self._tray = SystemTrayIcon(self)
        self._settings_win = SettingsWindow(self)
        self._overlay = RecordingOverlay()

        self._wire_signals()
        self._wire_hotkeys()
        self._tray.show()

        # Restore transcript history from the previous session
        if self.settings.transcript_history:
            self._last_transcript = self.settings.transcript_history[0]
            self._tray.update_paste_again_visible(True, self._last_transcript)
            self._tray.update_history(self.settings.transcript_history)

        global _app_ref
        _app_ref = self

        _apply_launch_at_login(self.settings.launch_at_login)

        if not self.settings.has_completed_setup or not self.settings.api_key:
            self.open_settings()

    def quit(self) -> None:
        self._hotkey.stop()
        self._qt_app.quit()

    # ------------------------------------------------------------------
    # Recording pipeline
    # ------------------------------------------------------------------

    def toggle_recording(self) -> None:
        if self._is_recording:
            self._stop_recording()
        else:
            self._begin_start_sequence(command_mode=False)

    def _begin_start_sequence(self, command_mode: bool = False, ai_mode: bool = False) -> None:
        """Take context snapshot, apply start delay, then start recording."""
        snap = self._context.get_selection_snapshot(use_clipboard_fallback=True)
        self._pending_selection = snap
        self._is_ai_mode = ai_mode

        # Decide command mode (skip auto-detection when AI mode is active)
        if not command_mode and not ai_mode and self.settings.command_mode_enabled:
            if self.settings.command_mode_style == "automatic":
                command_mode = bool(snap.get("selected_text"))

        delay_ms = self.settings.shortcut_start_delay_ms
        if delay_ms > 0:
            threading.Thread(
                target=self._delayed_start,
                args=(command_mode, delay_ms / 1000.0),
                daemon=True,
            ).start()
        else:
            self._start_recording(command_mode)

    def _delayed_start(self, command_mode: bool, delay_s: float) -> None:
        time.sleep(delay_s)
        self._start_recording(command_mode)

    def _start_recording(self, command_mode: bool = False) -> None:
        with self._pipeline_lock:
            if self._is_recording:
                return
            self._is_recording = True
            self._is_command_mode = command_mode

        _play_sound(_MB_ICONASTERISK)   # "Tink" — recording started
        if self._is_ai_mode:
            self._signals.state_ai_recording.emit()
        else:
            self._signals.state_recording.emit(command_mode)

        try:
            self._audio.start_recording()
        except AudioServiceError as exc:
            logger.error("Mic error: %s", exc)
            _play_sound(_MB_ICONHAND)
            self._signals.show_error.emit(str(exc))
            with self._pipeline_lock:
                self._is_recording = False
            self._signals.state_idle.emit()

    def _stop_recording(self) -> None:
        with self._pipeline_lock:
            if not self._is_recording:
                return
            self._is_recording = False

        self._signals.state_processing.emit()
        threading.Thread(target=self._run_pipeline, daemon=True).start()

    def _run_pipeline(self) -> None:
        try:
            wav = self._audio.stop_recording()
        except AudioServiceError as exc:
            logger.warning("stop_recording: %s", exc)
            self._signals.state_idle.emit()
            return

        snap = self._pending_selection or {}
        self._pending_selection = None
        is_ai_mode = self._is_ai_mode
        self._is_ai_mode = False

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(self._pipeline_async(wav, snap, is_ai_mode))
        finally:
            loop.close()

    async def _pipeline_async(self, wav: bytes, snap: dict, is_ai_mode: bool = False) -> None:
        """Full async pipeline: transcription + context inference → cleanup/generate → paste."""
        # Friendly early error if no API key configured
        if not self.settings.api_key:
            _play_sound(_MB_ICONHAND)
            self._signals.show_error.emit(
                "No API key configured. Open Settings to add your Groq API key."
            )
            self._signals.state_idle.emit()
            return

        selected_text = snap.get("selected_text") or ""
        client = self._make_groq_client()

        # Capture screenshot (CPU-bound, but fast enough to run inline)
        screenshot: str | None = None
        if self.settings.context_enabled:
            screenshot = self._context.capture_screenshot(
                max_dimension=self.settings.context_screenshot_max_dimension
            )

        # Run transcription and context inference CONCURRENTLY to save time
        if self.settings.context_enabled and self.settings.api_key:
            results = await asyncio.gather(
                client.transcribe(wav),
                client.infer_context(
                    app_name=snap.get("app_name"),
                    window_title=snap.get("window_title"),
                    selected_text=selected_text or None,
                    screenshot_data_url=screenshot,
                    context_prompt=self.settings.custom_context_prompt,
                    context_model=self.settings.context_model,
                    context_timeout=self.settings.context_timeout,
                ),
                return_exceptions=True,
            )
            transcript_result, context_result = results

            if isinstance(transcript_result, Exception):
                logger.error("Transcription error: %s", transcript_result)
                _play_sound(_MB_ICONHAND)
                self._signals.show_error.emit(str(transcript_result))
                self._signals.state_idle.emit()
                return

            transcript: str = transcript_result
            # If context inference failed, fall back to plain metadata
            context_str: str = (
                context_result
                if isinstance(context_result, str)
                else self._build_context_string(snap)
            )
        else:
            # Context disabled — only transcribe
            try:
                transcript = await client.transcribe(wav)
            except Exception as exc:
                logger.error("Transcription error: %s", exc)
                _play_sound(_MB_ICONHAND)
                self._signals.show_error.emit(str(exc))
                self._signals.state_idle.emit()
                return
            context_str = self._build_context_string(snap)

        if not transcript:
            self._signals.state_idle.emit()
            return

        # Voice macros checked before cleanup
        macro_result = self._check_voice_macros(transcript)
        if macro_result is not None:
            self._last_transcript = macro_result
            self._signals.update_last_transcript.emit(macro_result)
            _play_sound(_MB_OK)
            self._signals.paste_text.emit(macro_result, False)
            self._signals.state_idle.emit()
            return

        # Keyword detection: if not already in AI mode, check for intent trigger phrases
        if not is_ai_mode and _INTENT_TRIGGER_RE.match(transcript):
            is_ai_mode = True

        use_command_mode = self._is_command_mode and bool(selected_text) and not is_ai_mode
        vocabulary = _parse_vocabulary(self.settings.custom_vocabulary)

        try:
            if is_ai_mode:
                cleaned = await client.generate(
                    transcript=transcript,
                    context=context_str,
                    vocabulary=vocabulary,
                    output_language=self.settings.output_language,
                )
                press_enter = False
            elif use_command_mode:
                cleaned = await client.command_transform(
                    selected_text=selected_text,
                    voice_command=transcript,
                    context=context_str,
                    vocabulary=vocabulary,
                    output_language=self.settings.output_language,
                )
                press_enter = False
            else:
                cleaned = await client.cleanup(
                    transcript=transcript,
                    context=context_str,
                    vocabulary=vocabulary,
                    system_prompt=self.settings.custom_system_prompt,
                    output_language=self.settings.output_language,
                )
                cleaned, press_enter = self._check_press_enter(cleaned)
        except EmptyTranscriptError:
            self._signals.state_idle.emit()
            return
        except Exception as exc:
            logger.error("Post-processing error: %s", exc)
            _play_sound(_MB_ICONHAND)
            self._signals.show_error.emit(str(exc))
            self._signals.state_idle.emit()
            return

        self._last_transcript = cleaned
        self._signals.update_last_transcript.emit(cleaned)
        _play_sound(_MB_OK)
        self._signals.paste_text.emit(cleaned, press_enter)
        self._signals.state_idle.emit()

    # ------------------------------------------------------------------
    # Public actions
    # ------------------------------------------------------------------

    def paste_again(self) -> None:
        if self._last_transcript:
            self.paste_history_item(self._last_transcript)

    def paste_history_item(self, text: str) -> None:
        """Paste a specific transcript from history into the focused app."""
        if not text:
            return
        def _do():
            # Give the tray menu time to close and focus to return to the target app
            time.sleep(0.15)
            try:
                self._paste.inject_text(
                    text, restore_clipboard=self.settings.preserve_clipboard
                )
            except Exception as exc:
                logger.error("Paste failed: %s", exc)
                self._signals.show_error.emit(f"Paste failed. ({exc})")
        threading.Thread(target=_do, daemon=True).start()

    def _push_history(self, text: str) -> None:
        """Insert *text* at the front of transcript history (deduped, capped)."""
        hist = self.settings.transcript_history
        if text in hist:
            hist.remove(text)
        hist.insert(0, text)
        limit = max(1, self.settings.transcript_history_limit)
        del hist[limit:]
        try:
            self.settings.save()
        except Exception as exc:
            logger.warning("Could not persist transcript history: %s", exc)

    def open_settings(self) -> None:
        if self._settings_win:
            self._settings_win.show()
            self._settings_win.raise_()
            self._settings_win.activateWindow()

    def on_settings_saved(self) -> None:
        self.settings.has_completed_setup = True
        self.settings.save()
        self._context._enabled = self.settings.context_enabled
        _apply_launch_at_login(self.settings.launch_at_login)
        self._wire_hotkeys()

    # ------------------------------------------------------------------
    # Feature helpers
    # ------------------------------------------------------------------

    def _check_press_enter(self, text: str) -> tuple[str, bool]:
        """Strip 'press enter' suffix from cleaned text. Returns (text, should_press)."""
        if not self.settings.press_enter_voice_command:
            return text, False
        m = _PRESS_ENTER_RE.search(text)
        if m:
            stripped = text[: m.start()].rstrip(" ,.")
            return stripped, True
        return text, False

    def _check_voice_macros(self, transcript: str) -> str | None:
        """Return macro payload if transcript matches a voice macro, else None."""
        if not self.settings.voice_macros:
            return None
        normalized = transcript.strip().lower()
        for macro in self.settings.voice_macros:
            cmd = macro.get("command", "").strip().lower()
            if cmd and cmd == normalized:
                return macro.get("payload", "")
        return None

    def _build_context_string(self, snap: dict) -> str:
        parts: list[str] = []
        if snap.get("app_name"):
            parts.append(f"App: {snap['app_name']}")
        if snap.get("window_title"):
            parts.append(f"Window: {snap['window_title']}")
        if snap.get("selected_text"):
            parts.append(f"Selected text: {snap['selected_text']}")
        return "\n".join(parts)[:500]

    # ------------------------------------------------------------------
    # Wiring
    # ------------------------------------------------------------------

    def _wire_signals(self) -> None:
        def on_idle():
            if self._tray:
                self._tray.set_state_idle()
                self._tray.update_dictate_label(False)
            if self._overlay:
                self._overlay.hide_overlay()

        def on_recording(cmd_mode: bool):
            if self._tray:
                self._tray.set_state_recording(cmd_mode)
                self._tray.update_dictate_label(True)
            if self._overlay:
                self._overlay.show_recording(command_mode=cmd_mode)

        def on_ai_recording():
            if self._tray:
                self._tray.set_state_recording(False)
                self._tray.update_dictate_label(True)
            if self._overlay:
                self._overlay.show_ai_recording()

        def on_processing():
            if self._tray:
                self._tray.set_state_processing()
            if self._overlay:
                self._overlay.show_processing()

        def on_error(msg: str):
            if self._tray:
                self._tray.show_error(msg)
            if self._overlay:
                self._overlay.hide_overlay()

        def on_paste(text: str, press_enter: bool):
            def _do():
                try:
                    self._paste.inject_text(
                        text, restore_clipboard=self.settings.preserve_clipboard
                    )
                    if press_enter:
                        time.sleep(0.08)
                        self._paste.press_enter()
                except Exception as exc:
                    logger.error("Paste failed: %s", exc)
                    self._signals.show_error.emit(
                        f"Paste failed — use the tray icon to paste again. ({exc})"
                    )
            threading.Thread(target=_do, daemon=True).start()

        def on_transcript(text: str):
            if text:
                self._push_history(text)
            if self._tray:
                self._tray.update_paste_again_visible(bool(text), text)
                self._tray.update_history(self.settings.transcript_history)

        self._signals.state_idle.connect(on_idle)
        self._signals.state_recording.connect(on_recording)
        self._signals.state_ai_recording.connect(on_ai_recording)
        self._signals.state_processing.connect(on_processing)
        self._signals.show_error.connect(on_error)
        self._signals.paste_text.connect(on_paste)
        self._signals.update_last_transcript.connect(on_transcript)

    def _wire_hotkeys(self) -> None:
        self._hotkey.stop()
        self._hotkey.on_hold_start(self._on_hold_start)
        self._hotkey.on_hold_end(self._on_hold_end)
        self._hotkey.on_toggle(self._on_toggle)
        self._hotkey.on_copy_again(self.paste_again)
        self._hotkey.on_ai_start(self._on_ai_hold_start)
        self._hotkey.on_ai_end(self._on_ai_hold_end)
        self._hotkey.reload(
            hold_key=self.settings.hold_shortcut,
            toggle_key=self.settings.toggle_shortcut,
            copy_again_key=self.settings.copy_again_shortcut,
            ai_key=self.settings.ai_shortcut,
        )

    def _on_hold_start(self) -> None:
        self._begin_start_sequence(command_mode=False, ai_mode=False)

    def _on_hold_end(self) -> None:
        self._stop_recording()

    def _on_toggle(self) -> None:
        if self._is_recording:
            self._stop_recording()
        else:
            self._begin_start_sequence(command_mode=False, ai_mode=False)

    def _on_ai_hold_start(self) -> None:
        self._begin_start_sequence(command_mode=False, ai_mode=True)

    def _on_ai_hold_end(self) -> None:
        self._stop_recording()

    def _make_groq_client(self) -> GroqClient:
        s = self.settings
        return GroqClient(
            api_key=s.api_key,
            transcription_model=s.transcription_model,
            llm_model=s.post_processing_model,
            base_url=s.api_base_url,
            transcription_api_url=s.transcription_api_url,
            transcription_api_key=s.transcription_api_key,
            timeout=s.transcription_timeout,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_app_ref: "FreeFlowApp | None" = None   # set by start() for sound guard


def _play_sound(sound_id: int) -> None:
    """Play a Windows MessageBeep sound. Silently ignored if sounds are disabled."""
    if _app_ref is not None and not _app_ref.settings.alert_sounds_enabled:
        return
    try:
        ctypes.windll.user32.MessageBeep(sound_id)
    except Exception:
        pass


def _parse_vocabulary(raw: str) -> list[str]:
    """Split custom_vocabulary string on commas, semicolons, or newlines."""
    return [v.strip() for v in re.split(r"[,;\n]", raw) if v.strip()]


def _apply_launch_at_login(enabled: bool) -> None:
    """Add or remove FreeFlow from HKCU\\...\\Run (Windows startup registry)."""
    _REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    _APP_NAME = "FreeFlow"
    try:
        import winreg
        import sys
        exe = sys.executable  # python.exe in dev, FreeFlow.exe from PyInstaller

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _REG_KEY, 0, winreg.KEY_SET_VALUE
        )
        with key:
            if enabled:
                winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, f'"{exe}"')
            else:
                try:
                    winreg.DeleteValue(key, _APP_NAME)
                except FileNotFoundError:
                    pass   # wasn't registered, nothing to do
    except Exception as exc:
        logger.warning("Could not update launch-at-login registry entry: %s", exc)
