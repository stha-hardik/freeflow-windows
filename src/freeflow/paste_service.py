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


class PasteService:
    """Writes text to the clipboard then simulates Ctrl+V via SendInput.

    Algorithm (mirrors the original Swift PasteManager):
      1. Save current clipboard snapshot
      2. Write text to clipboard
      3. SendInput: Ctrl down, V down, V up, Ctrl up
      4. Sleep 50 ms so the target app can process the paste
      5. Restore previous clipboard content
    """

    def inject_text(self, text: str) -> None:
        snapshot = self._clipboard_snapshot()
        try:
            self._write_clipboard(text)
            self._send_ctrl_v()
            time.sleep(0.05)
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

    def _write_clipboard(self, text: str) -> None:
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()

    def _restore_clipboard(self, data: str) -> None:
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, data)
        finally:
            win32clipboard.CloseClipboard()

    # ------------------------------------------------------------------
    # SendInput
    # ------------------------------------------------------------------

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
