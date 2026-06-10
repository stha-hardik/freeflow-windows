"""PasteService — injects text into the focused app via SendInput + clipboard."""

from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes

import win32clipboard

logger = logging.getLogger(__name__)

# Windows virtual key codes
VK_CONTROL = 0x11
VK_V = 0x56
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1


# ULONG_PTR is pointer-sized: 8 bytes on 64-bit, 4 on 32-bit.
# Using c_void_p (same width) ensures the struct matches the Win32 ABI.
_ULONG_PTR = ctypes.c_void_p


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _MOUSEINPUT(ctypes.Structure):
    # Included only to set the union to the correct size on 64-bit Windows.
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", _KEYBDINPUT),
        ("mi", _MOUSEINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("_input", _INPUT_UNION)]


def _make_key_input(vk: int, flags: int = 0) -> _INPUT:
    inp = _INPUT()
    inp.type = INPUT_KEYBOARD
    inp._input.ki.wVk = vk
    inp._input.ki.dwFlags = flags
    return inp


# Modifier keys that must be physically released before sending Ctrl+V —
# a still-held Shift/Ctrl from the hotkey turns the paste into Ctrl+Shift+V etc.
_MODIFIER_VKS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, LWin, RWin


class PasteService:
    """Writes text to the clipboard then simulates Ctrl+V via SendInput.

    Algorithm (mirrors the original Swift PasteManager):
      1. Save current clipboard snapshot
      2. Write text to clipboard (with retries — clipboard managers lock it briefly)
      3. Verify the clipboard actually holds our text
      4. Wait for hotkey modifiers to be physically released
      5. SendInput: Ctrl down, V down, V up, Ctrl up
      6. Wait long enough for the target app to read the clipboard
      7. Restore previous clipboard content (only if restore_clipboard)
    """

    def inject_text(self, text: str, restore_clipboard: bool = True) -> None:
        snapshot = self._clipboard_snapshot() if restore_clipboard else None
        try:
            self._write_clipboard(text)
            self._verify_clipboard(text)
            self._wait_modifiers_released()
            self._send_ctrl_v()
            # Slow apps (Electron, busy windows) read the clipboard well after
            # the keystroke lands — restoring too early pastes the OLD content.
            time.sleep(0.40)
        finally:
            if snapshot is not None:
                try:
                    self._restore_clipboard(snapshot)
                except Exception as exc:
                    logger.warning("Could not restore clipboard: %s", exc)

    # ------------------------------------------------------------------
    # Clipboard helpers
    # ------------------------------------------------------------------

    def _clipboard_snapshot(self) -> str | None:
        """Return the current CF_UNICODETEXT clipboard string, or None."""
        try:
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                    return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                return None
            finally:
                win32clipboard.CloseClipboard()
        except Exception as exc:
            logger.warning("Could not snapshot clipboard: %s", exc)
            return None

    def _set_clipboard_text(self, text: str) -> None:
        """Open → empty → set → close, with retries.

        OpenClipboard fails with access-denied when another process (clipboard
        history, cloud clipboard sync) holds the clipboard — retry briefly
        instead of dropping the paste.
        """
        last_exc: Exception | None = None
        for _ in range(8):
            try:
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
                finally:
                    win32clipboard.CloseClipboard()
                return
            except Exception as exc:
                last_exc = exc
                time.sleep(0.04)
        raise RuntimeError(f"Clipboard is locked by another app: {last_exc}")

    def _write_clipboard(self, text: str) -> None:
        self._set_clipboard_text(text)

    def _restore_clipboard(self, data: str) -> None:
        self._set_clipboard_text(data)

    def _verify_clipboard(self, expected: str) -> None:
        """Read the clipboard back; rewrite once if something replaced it."""
        for attempt in range(2):
            if self._clipboard_snapshot() == expected:
                return
            logger.warning("Clipboard content was replaced before paste (attempt %d)", attempt + 1)
            self._set_clipboard_text(expected)
        # Proceed regardless — a final mismatch is logged above.

    # ------------------------------------------------------------------
    # SendInput
    # ------------------------------------------------------------------

    def _wait_modifiers_released(self, timeout: float = 1.0) -> None:
        """Block until no modifier key is physically held (max *timeout* s)."""
        user32 = ctypes.windll.user32
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in _MODIFIER_VKS):
                return
            time.sleep(0.02)
        logger.warning("Modifier keys still held after %.1fs — pasting anyway", timeout)

    def press_enter(self) -> None:
        """Send a Return keypress — used by the 'press enter' voice command."""
        VK_RETURN = 0x0D
        inputs = (
            _make_key_input(VK_RETURN),
            _make_key_input(VK_RETURN, KEYEVENTF_KEYUP),
        )
        arr = (_INPUT * len(inputs))(*inputs)
        ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(_INPUT))

    def _send_ctrl_v(self) -> None:
        inputs = (
            _make_key_input(VK_CONTROL),               # Ctrl down
            _make_key_input(VK_V),                     # V down
            _make_key_input(VK_V, KEYEVENTF_KEYUP),    # V up
            _make_key_input(VK_CONTROL, KEYEVENTF_KEYUP),  # Ctrl up
        )
        arr = (_INPUT * len(inputs))(*inputs)
        sent = ctypes.windll.user32.SendInput(
            len(inputs), arr, ctypes.sizeof(_INPUT)
        )
        if sent != len(inputs):
            logger.warning("SendInput sent %d/%d events", sent, len(inputs))
