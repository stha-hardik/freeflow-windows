"""Tests for PasteService."""

import subprocess
import sys
import time
import pytest
import win32clipboard

from freeflow.paste_service import PasteService


def test_inject_text_writes_to_clipboard():
    """inject_text puts the text on the clipboard before Ctrl+V."""
    svc = PasteService()

    # Patch _send_ctrl_v so we can inspect clipboard state during injection
    sent = []
    original_send = svc._send_ctrl_v

    def capturing_send():
        win32clipboard.OpenClipboard()
        try:
            text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            sent.append(text)
        finally:
            win32clipboard.CloseClipboard()

    svc._send_ctrl_v = capturing_send
    svc.inject_text("hello freeflow")
    assert sent == ["hello freeflow"]


def test_clipboard_restored_after_inject():
    """Previous clipboard content is restored after injection."""
    original = "original clipboard content"
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, original)
    finally:
        win32clipboard.CloseClipboard()

    svc = PasteService()
    svc._send_ctrl_v = lambda: None  # Skip actual keypress
    svc.inject_text("temporary text")

    win32clipboard.OpenClipboard()
    try:
        restored = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()

    assert restored == original


def _focus_window(hwnd) -> bool:
    """Bring hwnd to the foreground, bypassing Windows focus-steal prevention.

    SetForegroundWindow only works when called from the thread that currently
    owns foreground rights.  We use AttachThreadInput to borrow those rights
    from whichever thread owns the foreground, make the call, then detach.
    """
    import ctypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    user32.ShowWindow(hwnd, 9)   # SW_RESTORE

    fg_hwnd = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
    my_tid = kernel32.GetCurrentThreadId()

    attached = False
    if fg_tid and fg_tid != my_tid:
        attached = bool(user32.AttachThreadInput(fg_tid, my_tid, True))

    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)

    if attached:
        user32.AttachThreadInput(fg_tid, my_tid, False)

    time.sleep(0.35)
    return user32.GetForegroundWindow() == hwnd


def _notepad_text(hwnd) -> str:
    """Read text from a Notepad window directly via WM_GETTEXT — no focus required.

    Uses EnumChildWindows to recursively find the edit control regardless of how
    deeply it is nested (Windows 11 Notepad wraps RichEditD2DPT inside NotepadTextBox).
    """
    import ctypes
    user32 = ctypes.windll.user32
    WM_GETTEXT = 0x000D
    WM_GETTEXTLENGTH = 0x000E
    _EDIT_CLASSES = {"Edit", "RichEditD2DPT", "RICHEDIT50W", "RichEdit20W"}

    found_hwnd = ctypes.c_int(0)

    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.POINTER(ctypes.c_int))
    def _cb(child_hwnd, _):
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(child_hwnd, cls_buf, 64)
        if cls_buf.value in _EDIT_CLASSES:
            found_hwnd.value = child_hwnd
            return False  # stop enumeration
        return True  # keep going

    user32.EnumChildWindows(hwnd, CB(_cb), 0)
    edit = found_hwnd.value
    if not edit:
        return ""

    length = user32.SendMessageW(edit, WM_GETTEXTLENGTH, 0, 0)
    buf = ctypes.create_unicode_buffer(length + 2)
    user32.SendMessageW(edit, WM_GETTEXT, length + 1, buf)
    return buf.value


def test_inject_text_into_notepad():
    """Integration: open Notepad, inject text, read it back via WM_GETTEXT (no focus needed)."""
    import ctypes

    proc = subprocess.Popen(["notepad.exe"])
    try:
        user32 = ctypes.windll.user32
        hwnd = None
        for _ in range(30):
            time.sleep(0.3)
            hwnd = user32.FindWindowW("Notepad", None)
            if hwnd:
                break

        if not hwnd:
            pytest.skip("Could not find Notepad window")

        # Wait until the edit control is ready (WinUI3 Notepad renders async)
        for _ in range(15):
            if _notepad_text(hwnd) is not None:
                break
            time.sleep(0.2)

        # Focus Notepad so SendInput (Ctrl+V) targets its edit control
        focused = _focus_window(hwnd)
        if not focused:
            time.sleep(0.4)
            focused = _focus_window(hwnd)

        # Skip rather than fail if focus couldn't be established — this means
        # another window (e.g. the user's browser) took foreground rights.
        # SendInput is keyboard-event based and will go to whatever is focused;
        # it's not a bug in PasteService, it's an environment constraint.
        if not focused:
            pytest.skip("Could not give Notepad foreground focus — another window owns it")

        # Last-chance check: skip if focus moved away while we were waiting
        import ctypes as _ct
        if _ct.windll.user32.GetForegroundWindow() != hwnd:
            pytest.skip("Focus moved away from Notepad before injection")

        svc = PasteService()
        svc.inject_text("hello freeflow")

        # Retry read for up to 2 seconds — allows slow machines/busy CI
        content = ""
        for _ in range(10):
            time.sleep(0.2)
            content = _notepad_text(hwnd)
            if "hello freeflow" in content:
                break

        assert "hello freeflow" in content, f"Expected 'hello freeflow' in {content!r}"
    finally:
        proc.terminate()


def test_context_service_returns_string():
    """ContextService.get_context() returns a string (never raises)."""
    from freeflow.context_service import ContextService
    svc = ContextService(enabled=True)
    result = svc.get_context()
    assert isinstance(result, str)


def test_context_service_disabled_returns_empty():
    from freeflow.context_service import ContextService
    svc = ContextService(enabled=False)
    assert svc.get_context() == ""
    snap = svc.get_selection_snapshot()
    assert snap["selected_text"] is None


def test_context_snapshot_keys():
    from freeflow.context_service import ContextService
    svc = ContextService(enabled=True)
    snap = svc.get_selection_snapshot()
    assert "app_name" in snap
    assert "window_title" in snap
    assert "selected_text" in snap
