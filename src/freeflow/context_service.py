"""ContextService — reads focused window text via Windows UIAutomation and clipboard."""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import io
import logging
import time
import threading

logger = logging.getLogger(__name__)

_CONTEXT_MAX_CHARS = 500


class ContextService:
    """Reads context from the active window using Windows UIAutomation.

    Falls back to Win32 + clipboard-trick if UIAutomation is unavailable.
    Never raises — returns empty string / None on any error.

    Windows platform note: macOS Accessibility API gives richer inline text
    access than UIAutomation. For selected-text detection we fall back to a
    Ctrl+C clipboard round-trip when UIAutomation returns nothing, which is
    reliable across virtually all apps (Notepad, VS Code, browsers, etc.).
    """

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self._uia = None
        self._uia_lock = threading.Lock()
        self._init_uia()

    def _init_uia(self) -> None:
        try:
            import comtypes.client
            comtypes.client.GetModule("UIAutomationClient.dll")
            import comtypes.gen.UIAutomationClient as uiac
            self._uia = comtypes.client.CreateObject(
                uiac.CUIAutomation._reg_clsid_,
                interface=uiac.IUIAutomation,
            )
        except Exception as exc:
            logger.debug("UIAutomation init failed (will use fallback): %s", exc)
            self._uia = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_selection_snapshot(self, use_clipboard_fallback: bool = False) -> dict:
        """Return app_name, window_title, and selected_text for the active window.

        Selected text is detected via UIAutomation first. If UIAutomation returns
        nothing AND use_clipboard_fallback is True, a Ctrl+C clipboard round-trip
        is used to capture whatever text is currently selected. The fallback must
        only be enabled from the dictation pipeline (not from general observers or
        tests) because it sends a system-wide Ctrl+C keystroke.
        """
        if not self._enabled:
            return {"app_name": None, "window_title": None, "selected_text": None}
        try:
            snap = self._read_snapshot()
            if snap.get("selected_text") is None and use_clipboard_fallback:
                snap["selected_text"] = self._get_selected_text_via_clipboard()
            return snap
        except Exception as exc:
            logger.debug("get_selection_snapshot failed: %s", exc)
            return {"app_name": None, "window_title": None, "selected_text": None}

    def get_context(self) -> str:
        """Return up to 500 chars of context (app, window, selection) as a string."""
        if not self._enabled:
            return ""
        try:
            snap = self._read_snapshot()
            parts: list[str] = []
            if snap.get("app_name"):
                parts.append(f"App: {snap['app_name']}")
            if snap.get("window_title"):
                parts.append(f"Window: {snap['window_title']}")
            if snap.get("selected_text"):
                parts.append(f"Selected text: {snap['selected_text']}")
            return "\n".join(parts)[:_CONTEXT_MAX_CHARS]
        except Exception as exc:
            logger.debug("get_context failed: %s", exc)
            return ""

    def capture_screenshot(self, max_dimension: int = 1024) -> str | None:
        """Return a JPEG screenshot of the full screen as a base64 data-URL.

        Windows note: PIL.ImageGrab.grab() works without any system permission,
        unlike macOS which requires Screen Recording permission.
        """
        try:
            from PIL import Image, ImageGrab
            img = ImageGrab.grab()
            w, h = img.size
            if max(w, h) > max_dimension:
                scale = max_dimension / max(w, h)
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=55)
            b64 = base64.b64encode(buf.getvalue()).decode()
            if len(b64) > 500_000:
                # Too large — try lower quality
                buf2 = io.BytesIO()
                img.save(buf2, format="JPEG", quality=30)
                b64 = base64.b64encode(buf2.getvalue()).decode()
            return f"data:image/jpeg;base64,{b64}" if len(b64) <= 500_000 else None
        except Exception as exc:
            logger.debug("Screenshot capture failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Selected-text via clipboard round-trip
    # ------------------------------------------------------------------

    def _get_selected_text_via_clipboard(self) -> str | None:
        """Copy selection to clipboard via Ctrl+C and read it back.

        Saves and restores the clipboard so the user's content is preserved.
        Returns None if nothing was selected or if the clipboard didn't change.
        """
        try:
            import win32clipboard
            from freeflow.paste_service import _INPUT, _make_key_input
            VK_CONTROL = 0x11
            VK_C = 0x43
            KEYEVENTF_KEYUP = 0x0002

            # --- Save current clipboard ---
            saved: str | None = None
            try:
                win32clipboard.OpenClipboard()
                if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                    saved = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                # Clear clipboard so we can detect a new copy
                win32clipboard.EmptyClipboard()
                win32clipboard.CloseClipboard()
            except Exception:
                return None

            # --- Send Ctrl+C ---
            inputs = (
                _make_key_input(VK_CONTROL),
                _make_key_input(VK_C),
                _make_key_input(VK_C, KEYEVENTF_KEYUP),
                _make_key_input(VK_CONTROL, KEYEVENTF_KEYUP),
            )
            arr = (_INPUT * len(inputs))(*inputs)
            ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(_INPUT))
            time.sleep(0.12)

            # --- Read new clipboard content ---
            selected: str | None = None
            try:
                win32clipboard.OpenClipboard()
                if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                    selected = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                win32clipboard.EmptyClipboard()
                if saved is not None:
                    win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, saved)
                win32clipboard.CloseClipboard()
            except Exception:
                pass

            return selected if selected else None
        except Exception as exc:
            logger.debug("Clipboard selection trick failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Internal snapshot helpers
    # ------------------------------------------------------------------

    def _read_snapshot(self) -> dict:
        with self._uia_lock:
            if self._uia is not None:
                return self._read_via_uia()
        return self._read_via_win32()

    def _read_via_uia(self) -> dict:
        try:
            import comtypes.gen.UIAutomationClient as uiac

            focused = self._uia.GetFocusedElement()
            if focused is None:
                return self._read_via_win32()

            selected_text: str | None = None
            try:
                text_pattern = focused.GetCurrentPattern(uiac.UIA_TextPatternId)
                if text_pattern:
                    tp = text_pattern.QueryInterface(uiac.IUIAutomationTextPattern)
                    selections = tp.GetSelection()
                    if selections.Length > 0:
                        rng = selections.GetElement(0)
                        selected_text = rng.GetText(-1) or None
            except Exception:
                pass

            window_title: str | None = None
            try:
                condition = self._uia.CreatePropertyCondition(
                    uiac.UIA_ControlTypePropertyId,
                    uiac.UIA_WindowControlTypeId,
                )
                walker = self._uia.CreateTreeWalker(condition)
                parent = walker.GetParentElement(focused)
                if parent:
                    window_title = parent.CurrentName or None
            except Exception:
                pass

            app_name: str | None = None
            try:
                app_name = _process_name_from_pid(focused.CurrentProcessId)
            except Exception:
                pass

            return {
                "app_name": app_name,
                "window_title": window_title,
                "selected_text": selected_text,
            }
        except Exception as exc:
            logger.debug("UIAutomation read failed: %s", exc)
            return self._read_via_win32()

    def _read_via_win32(self) -> dict:
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return {"app_name": None, "window_title": None, "selected_text": None}

            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            window_title = buf.value or None

            pid = ctypes.wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            app_name = _process_name_from_pid(pid.value)

            return {
                "app_name": app_name,
                "window_title": window_title,
                "selected_text": None,
            }
        except Exception:
            return {"app_name": None, "window_title": None, "selected_text": None}


def _process_name_from_pid(pid: int) -> str | None:
    try:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            buf = ctypes.create_unicode_buffer(260)
            size = ctypes.c_ulong(260)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                path = buf.value
                return path.rsplit("\\", 1)[-1].replace(".exe", "") if path else None
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return None
