"""HotkeyService — global hotkey monitoring via the keyboard library.

Supports both single keys ("right ctrl") and combinations ("right ctrl + shift").

Single keys use on_press_key / on_release_key (most reliable).
Combinations use add_hotkey for the press, plus per-component on_release_key
hooks so that releasing ANY key in the combo ends a hold-to-talk session.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

import keyboard

logger = logging.getLogger(__name__)


def _parse_components(hotkey: str) -> list[str]:
    """Split 'right ctrl + shift' into ['right ctrl', 'shift']."""
    return [k.strip() for k in hotkey.split("+") if k.strip()]


def _is_combo(hotkey: str) -> bool:
    return len(_parse_components(hotkey)) > 1


class HotkeyService:
    """Registers global hotkeys for hold-to-talk and toggle-to-talk.

    Hold-to-talk:  press key/combo → start_recording, release → stop_recording
    Toggle-to-talk: tap key/combo → start, tap again → stop
    Latch:          during hold, if toggle shortcut fires →
                    switch to toggle mode without stopping

    Key format (case-insensitive):
        Single key:   "right ctrl",  "f9",  "right shift",  "caps lock"
        Combination:  "right ctrl + shift",  "ctrl + alt + f9"
    """

    def __init__(self) -> None:
        self._hold_key: str = ""
        self._toggle_key: str = ""
        self._copy_again_key: str = ""
        self._ai_key: str = ""

        self._hold_start_cb: Callable | None = None
        self._hold_end_cb: Callable | None = None
        self._toggle_cb: Callable | None = None
        self._copy_again_cb: Callable | None = None
        self._ai_start_cb: Callable | None = None
        self._ai_end_cb: Callable | None = None

        self._hold_active = False
        self._toggle_active = False
        self._toggle_stop_armed = False
        self._ai_hold_active = False

        self._hooks: list = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Callback registration
    # ------------------------------------------------------------------

    def on_hold_start(self, callback: Callable) -> None:
        self._hold_start_cb = callback

    def on_hold_end(self, callback: Callable) -> None:
        self._hold_end_cb = callback

    def on_toggle(self, callback: Callable) -> None:
        self._toggle_cb = callback

    def on_copy_again(self, callback: Callable) -> None:
        self._copy_again_cb = callback

    def on_ai_start(self, callback: Callable) -> None:
        self._ai_start_cb = callback

    def on_ai_end(self, callback: Callable) -> None:
        self._ai_end_cb = callback

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def reload(
        self,
        hold_key: str = "",
        toggle_key: str = "",
        copy_again_key: str = "",
        ai_key: str = "",
    ) -> None:
        """Unregister all hooks then re-register with the supplied key names."""
        self.stop()
        self._hold_key = hold_key.strip().lower()
        self._toggle_key = toggle_key.strip().lower()
        self._copy_again_key = copy_again_key.strip().lower()
        self._ai_key = ai_key.strip().lower()
        self._hold_active = False
        self._toggle_active = False
        self._toggle_stop_armed = False
        self._ai_hold_active = False
        self._register_hooks()

    def stop(self) -> None:
        for h in self._hooks:
            try:
                keyboard.unhook(h)
            except Exception:
                try:
                    keyboard.remove_hotkey(h)
                except Exception:
                    pass
        self._hooks.clear()

    # ------------------------------------------------------------------
    # Validation (public — used by SettingsWindow)
    # ------------------------------------------------------------------

    @staticmethod
    def is_valid_key(key: str) -> bool:
        """Return True if every component of *key* is a known key name.

        Accepts single keys ("right ctrl", "f9") and combinations
        ("right ctrl + shift", "ctrl + alt + f9").
        """
        if not key:
            return False
        components = _parse_components(key)
        if not components:
            return False
        try:
            for k in components:
                keyboard.key_to_scan_codes(k)
            return True
        except (ValueError, KeyError):
            return False

    # ------------------------------------------------------------------
    # Hook registration
    # ------------------------------------------------------------------

    def _register_hooks(self) -> None:
        # suppress=False throughout — we only observe, never consume.
        # This keeps Caps Lock, Shift, scroll and everything else intact.

        if self._hold_key:
            if not self.is_valid_key(self._hold_key):
                logger.warning("Hold shortcut %r is invalid — hook skipped.", self._hold_key)
            elif _is_combo(self._hold_key):
                self._register_combo_hold(self._hold_key)
            else:
                self._hooks.append(
                    keyboard.on_press_key(self._hold_key, self._on_hold_press, suppress=False)
                )
                self._hooks.append(
                    keyboard.on_release_key(self._hold_key, self._on_hold_release, suppress=False)
                )

        if self._toggle_key and self._toggle_key != self._hold_key:
            if not self.is_valid_key(self._toggle_key):
                logger.warning("Toggle shortcut %r is invalid — hook skipped.", self._toggle_key)
            elif _is_combo(self._toggle_key):
                self._register_combo_press(self._toggle_key, self._on_toggle_press)
            else:
                self._hooks.append(
                    keyboard.on_press_key(self._toggle_key, self._on_toggle_press, suppress=False)
                )

        if self._copy_again_key:
            if not self.is_valid_key(self._copy_again_key):
                logger.warning("Paste Again shortcut %r is invalid — hook skipped.", self._copy_again_key)
            elif _is_combo(self._copy_again_key):
                self._register_combo_press(self._copy_again_key, self._on_copy_again_press)
            else:
                self._hooks.append(
                    keyboard.on_press_key(
                        self._copy_again_key, self._on_copy_again_press, suppress=False
                    )
                )

        if self._ai_key:
            if not self.is_valid_key(self._ai_key):
                logger.warning("AI shortcut %r is invalid — hook skipped.", self._ai_key)
            elif _is_combo(self._ai_key):
                self._register_combo_ai_hold(self._ai_key)
            else:
                self._hooks.append(
                    keyboard.on_press_key(self._ai_key, self._on_ai_press, suppress=False)
                )
                self._hooks.append(
                    keyboard.on_release_key(self._ai_key, self._on_ai_release, suppress=False)
                )

    def _register_combo_hold(self, hotkey: str) -> None:
        """Hold-to-talk for a multi-key combination.

        Press:   add_hotkey fires when all keys are down simultaneously.
        Release: any component key going up while _hold_active → stop.
        """
        try:
            h = keyboard.add_hotkey(hotkey, self._on_hold_press, suppress=False)
            self._hooks.append(h)
        except Exception as exc:
            logger.warning("Could not register combo hold %r: %s", hotkey, exc)
            return

        # Release: hook each component individually
        for component in _parse_components(hotkey):
            def _make_release_cb():
                def _cb(_event):
                    if self._hold_active:
                        self._on_hold_release(_event)
                return _cb
            try:
                self._hooks.append(
                    keyboard.on_release_key(component, _make_release_cb(), suppress=False)
                )
            except Exception as exc:
                logger.warning("Release hook for %r in combo %r failed: %s", component, hotkey, exc)

    def _register_combo_press(self, hotkey: str, callback: Callable) -> None:
        """Press-only hotkey for a combination (toggle / paste-again)."""
        try:
            h = keyboard.add_hotkey(hotkey, callback, suppress=False)
            self._hooks.append(h)
        except Exception as exc:
            logger.warning("Could not register combo %r: %s", hotkey, exc)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _on_hold_press(self, _event=None) -> None:
        with self._lock:
            if self._toggle_active:
                return
            if self._hold_active:
                return
            self._hold_active = True
        if self._hold_start_cb:
            self._hold_start_cb()

    def _on_hold_release(self, _event=None) -> None:
        with self._lock:
            if not self._hold_active:
                return
            if self._toggle_active:
                self._hold_active = False
                return
            self._hold_active = False
        if self._hold_end_cb:
            self._hold_end_cb()

    def _on_toggle_press(self, _event=None) -> None:
        with self._lock:
            if self._hold_active and not self._toggle_active:
                # Latch: already recording via hold → stay recording in toggle mode
                self._hold_active = False
                self._toggle_active = True
                self._toggle_stop_armed = False
                return

            if not self._toggle_active:
                self._toggle_active = True
                self._toggle_stop_armed = False
                cb = self._toggle_cb
            else:
                self._toggle_active = False
                self._toggle_stop_armed = False
                cb = self._toggle_cb

        if cb:
            cb()

    def _on_copy_again_press(self, _event=None) -> None:
        if self._copy_again_cb:
            self._copy_again_cb()

    def _register_combo_ai_hold(self, hotkey: str) -> None:
        """Hold-to-talk for the AI mode combination key."""
        try:
            h = keyboard.add_hotkey(hotkey, self._on_ai_press, suppress=False)
            self._hooks.append(h)
        except Exception as exc:
            logger.warning("Could not register combo AI hold %r: %s", hotkey, exc)
            return

        for component in _parse_components(hotkey):
            def _make_release_cb():
                def _cb(_event):
                    if self._ai_hold_active:
                        self._on_ai_release(_event)
                return _cb
            try:
                self._hooks.append(
                    keyboard.on_release_key(component, _make_release_cb(), suppress=False)
                )
            except Exception as exc:
                logger.warning("AI release hook for %r in combo %r failed: %s", component, hotkey, exc)

    def _on_ai_press(self, _event=None) -> None:
        with self._lock:
            if self._ai_hold_active:
                return
            self._ai_hold_active = True
        if self._ai_start_cb:
            self._ai_start_cb()

    def _on_ai_release(self, _event=None) -> None:
        with self._lock:
            if not self._ai_hold_active:
                return
            self._ai_hold_active = False
        if self._ai_end_cb:
            self._ai_end_cb()
