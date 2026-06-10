"""SystemTrayIcon — tray icon, menu, and state management."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

if TYPE_CHECKING:
    from freeflow.app import FreeFlowApp

_ASSETS = Path(__file__).parent / "assets"


def _icon(name: str) -> QIcon:
    path = _ASSETS / name
    if path.exists():
        return QIcon(str(path))
    return QIcon()


class SystemTrayIcon(QSystemTrayIcon):
    """Tray icon with three states: idle, recording, processing."""

    def __init__(self, app: "FreeFlowApp") -> None:
        super().__init__()
        self._app = app

        self._icon_idle = _icon("icon_idle.png")
        self._icon_recording = _icon("icon_recording.png")
        self._icon_processing = _icon("icon_processing.png")

        self.setIcon(self._icon_idle)
        self.setToolTip("FreeFlow")

        self._menu = QMenu()
        self._build_menu()
        self.setContextMenu(self._menu)

        self.activated.connect(self._on_activated)

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def set_state_idle(self) -> None:
        self.setIcon(self._icon_idle)
        self.setToolTip("FreeFlow — Ready")
        self._update_status_text("Ready")

    def set_state_recording(self, command_mode: bool = False) -> None:
        self.setIcon(self._icon_recording)
        label = "Edit Mode — Recording…" if command_mode else "Recording…"
        self.setToolTip(f"FreeFlow — {label}")
        self._update_status_text(label)

    def set_state_processing(self) -> None:
        self.setIcon(self._icon_processing)
        self.setToolTip("FreeFlow — Processing…")
        self._update_status_text("Processing…")

    def show_error(self, message: str) -> None:
        self.showMessage("FreeFlow", message, QSystemTrayIcon.MessageIcon.Critical, 4000)

    def show_info(self, title: str, message: str) -> None:
        self.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 3000)

    # ------------------------------------------------------------------
    # Menu construction
    # ------------------------------------------------------------------

    def _build_menu(self) -> None:
        m = self._menu
        m.clear()

        # Title (greyed)
        title_action = m.addAction("FreeFlow")
        title_action.setEnabled(False)

        # Status
        self._status_action = m.addAction("Ready")
        self._status_action.setEnabled(False)

        m.addSeparator()

        # Start/Stop Dictating
        self._dictate_action = m.addAction("Start Dictating")
        self._dictate_action.triggered.connect(self._on_toggle_recording)

        m.addSeparator()

        # Paste Again
        self._paste_again_action = m.addAction("Paste Again")
        self._paste_again_action.triggered.connect(self._on_paste_again)
        self._paste_again_action.setVisible(False)

        # Recent transcripts (history) — hidden until there is at least one entry
        self._history_menu = m.addMenu("Recent Transcripts")
        self._history_menu.menuAction().setVisible(False)

        m.addSeparator()

        # Settings
        settings_action = m.addAction("Settings…")
        settings_action.triggered.connect(self._on_open_settings)

        m.addSeparator()

        # Quit
        quit_action = m.addAction("Quit FreeFlow")
        quit_action.triggered.connect(self._on_quit)

    def _update_status_text(self, text: str) -> None:
        if hasattr(self, "_status_action"):
            self._status_action.setText(text)

    def update_dictate_label(self, is_recording: bool) -> None:
        label = "Stop Recording" if is_recording else "Start Dictating"
        self._dictate_action.setText(label)

    def update_paste_again_visible(self, visible: bool, snippet: str = "") -> None:
        self._paste_again_action.setVisible(visible)
        if visible and snippet:
            truncated = snippet[:35] + "…" if len(snippet) > 35 else snippet
            self._paste_again_action.setText(f'Paste Again  "{truncated}"')
        else:
            self._paste_again_action.setText("Paste Again")

    def update_history(self, items: list[str]) -> None:
        """Rebuild the Recent Transcripts submenu (most recent first)."""
        self._history_menu.clear()
        self._history_menu.menuAction().setVisible(bool(items))
        for text in items:
            label = text.replace("\n", " ")
            label = label[:48] + "…" if len(label) > 48 else label
            action = self._history_menu.addAction(label)
            action.triggered.connect(
                lambda _=False, t=text: self._app.paste_history_item(t)
            )

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # Left-click: paste the last transcript directly (one-click recovery).
            # Falls back to opening the menu when there is nothing to paste.
            if self._paste_again_action.isVisible():
                self._app.paste_again()
            else:
                self._menu.popup(self._menu.pos() if not self._menu.pos().isNull() else self.geometry().topLeft())

    def _on_toggle_recording(self) -> None:
        self._app.toggle_recording()

    def _on_paste_again(self) -> None:
        self._app.paste_again()

    def _on_open_settings(self) -> None:
        self._app.open_settings()

    def _on_quit(self) -> None:
        self._app.quit()
