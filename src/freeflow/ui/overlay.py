"""RecordingOverlay — small frameless window near the cursor during recording."""

from __future__ import annotations

import math
import time
from PyQt6.QtCore import Qt, QTimer, QPoint, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QColor, QPainter, QBrush, QPen, QFont
from PyQt6.QtWidgets import QWidget, QApplication


class RecordingOverlay(QWidget):
    """Frameless pill that appears near the cursor while recording or processing.

    States: idle (hidden), recording (red pulse), processing (grey spinner).
    """

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self._state = "idle"        # "idle" | "recording" | "processing"
        self._pulse = 0.0           # 0–1 animation value
        self._spinner_angle = 0.0
        self._is_command_mode = False

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 fps
        self._timer.timeout.connect(self._tick)

        self.setFixedSize(92, 28)
        self.hide()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def show_recording(self, command_mode: bool = False) -> None:
        self._state = "recording"
        self._is_command_mode = command_mode
        self._pulse = 0.0
        self._reposition()
        self.show()
        self._timer.start()

    def show_processing(self) -> None:
        self._state = "processing"
        self._spinner_angle = 0.0
        self._reposition()
        self.show()
        self._timer.start()

    def hide_overlay(self) -> None:
        self._state = "idle"
        self._timer.stop()
        self.hide()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _reposition(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geom = screen.geometry()
        # Position at top-centre of primary screen, just below task bar area
        x = geom.center().x() - self.width() // 2
        y = geom.top() + 4
        self.move(x, y)

    def _tick(self) -> None:
        if self._state == "recording":
            self._pulse = (self._pulse + 0.05) % (2 * math.pi)
        elif self._state == "processing":
            self._spinner_angle = (self._spinner_angle + 8) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._state == "idle":
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        radius = h // 2

        # Pill background
        painter.setBrush(QBrush(QColor(20, 20, 20, 230)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, w, h, radius, radius)

        if self._state == "recording":
            self._draw_recording(painter, w, h)
        elif self._state == "processing":
            self._draw_processing(painter, w, h)

        painter.end()

    def _draw_recording(self, painter: QPainter, w: int, h: int) -> None:
        # Pulsing red dot
        pulse = 0.6 + 0.4 * math.sin(self._pulse)
        dot_r = int(5 * pulse)
        cx, cy = 14, h // 2
        painter.setBrush(QBrush(QColor(220, 50, 50, 220)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(cx - dot_r, cy - dot_r, dot_r * 2, dot_r * 2)

        # Label
        label = "Edit Mode" if self._is_command_mode else "Recording…"
        painter.setPen(QPen(QColor(255, 255, 255, 220)))
        font = QFont("Segoe UI", 9, QFont.Weight.Medium)
        painter.setFont(font)
        painter.drawText(26, 0, w - 30, h, Qt.AlignmentFlag.AlignVCenter, label)

    def _draw_processing(self, painter: QPainter, w: int, h: int) -> None:
        # Spinning arc
        cx, cy, r = 14, h // 2, 7
        pen = QPen(QColor(160, 160, 160, 200), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        from PyQt6.QtCore import QRectF
        painter.drawArc(
            QRectF(cx - r, cy - r, r * 2, r * 2),
            int(-self._spinner_angle * 16),
            int(270 * 16),
        )

        # Label
        painter.setPen(QPen(QColor(200, 200, 200, 200)))
        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        painter.drawText(26, 0, w - 30, h, Qt.AlignmentFlag.AlignVCenter, "Processing…")
