"""RecordingOverlay — frameless aurora pill during recording/processing."""

from __future__ import annotations

import math
from PyQt6.QtCore import Qt, QTimer, QRectF, QPropertyAnimation, QEasingCurve, QPoint
from PyQt6.QtGui import QColor, QPainter, QBrush, QPen, QFont, QLinearGradient
from PyQt6.QtWidgets import QWidget, QApplication

# Aurora palette (sampled from brand orb)
_LAV  = QColor(194, 164, 224)
_PERI = QColor(168, 178, 239)
_SKY  = QColor(133, 184, 223)

# Phase offsets for 4 waveform bars — derived from CSS animation-delay / period
# delays: 0s, 0.18s, 0.36s, 0.10s on a 1.6s cycle → fraction × 2π
_BAR_PHASES  = [0.0, 0.707, 1.414, 0.393]
_BAR_HEIGHTS = [8, 14, 10, 6]   # base heights in px at full scale


class RecordingOverlay(QWidget):
    """Frameless pill that appears at the top-centre of the primary screen.

    States: idle (hidden), recording (aurora waveform bars), processing (periwinkle spinner).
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

        self._state = "idle"          # "idle" | "recording" | "processing"
        self._pulse = 0.0             # shared animation clock
        self._spinner_angle = 0.0
        self._is_command_mode = False

        self._timer = QTimer(self)
        self._timer.setInterval(33)   # ~30 fps
        self._timer.timeout.connect(self._tick)

        self.setFixedSize(148, 30)    # wider to fit waveform bars + label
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

    def show_ai_recording(self) -> None:
        self._state = "ai_recording"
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
        x = geom.center().x() - self.width() // 2
        y = geom.top() + 4
        self.move(x, y)

    def _tick(self) -> None:
        if self._state in ("recording", "ai_recording"):
            self._pulse = (self._pulse + 0.10) % (2 * math.pi)
        elif self._state == "processing":
            self._spinner_angle = (self._spinner_angle + 8) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._state == "idle":
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        r = h // 2

        # Dark base fill
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(18, 18, 22, 235)))
        painter.drawRoundedRect(0, 0, w, h, r, r)

        # Aurora gradient overlay (lavender → periwinkle → sky, horizontal)
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0.00, QColor(194, 164, 224, 51))   # lavender  0.20α
        grad.setColorAt(0.45, QColor(168, 178, 239, 46))   # periwinkle 0.18α
        grad.setColorAt(1.00, QColor(133, 184, 223, 36))   # sky       0.14α
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, w, h, r, r)

        # Aurora border
        pen = QPen(QColor(168, 178, 239, 46), 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(0, 0, w - 1, h - 1, r, r)

        if self._state in ("recording", "ai_recording"):
            self._draw_recording(painter, w, h)
        elif self._state == "processing":
            self._draw_processing(painter, w, h)

        painter.end()

    def _draw_recording(self, painter: QPainter, w: int, h: int) -> None:
        is_ai = self._state == "ai_recording"
        bar_w, gap_b = 3, 3
        n = len(_BAR_HEIGHTS)
        bars_w = n * bar_w + (n - 1) * gap_b   # 4×3 + 3×3 = 21 px

        if is_ai:
            label = "AI Mode…"
        elif self._is_command_mode:
            label = "Edit Mode"
        else:
            label = "Recording…"

        font = QFont("Segoe UI", 9, QFont.Weight.Medium)
        painter.setFont(font)
        fm = painter.fontMetrics()

        # Center the [bars  gap  label] group horizontally in the pill
        content_gap = 8
        x0 = max(8, (w - bars_w - content_gap - fm.horizontalAdvance(label)) // 2)
        cy = h // 2
        text_y = (h + fm.ascent() - fm.descent()) // 2

        for i, (base_h, phase_off) in enumerate(zip(_BAR_HEIGHTS, _BAR_PHASES)):
            scale = 0.55 + 0.45 * math.sin(self._pulse + phase_off)
            bh = max(2, int(base_h * scale))
            by = cy - bh // 2
            bx = x0 + i * (bar_w + gap_b)
            bar_grad = QLinearGradient(0, by, 0, by + bh)
            if is_ai:
                bar_grad.setColorAt(0, QColor(137, 199, 212, 230))  # mint
                bar_grad.setColorAt(1, QColor(133, 184, 223, 230))  # sky
            else:
                bar_grad.setColorAt(0, QColor(194, 164, 224, 230))  # lavender
                bar_grad.setColorAt(1, QColor(168, 178, 239, 230))  # periwinkle
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(bar_grad))
            painter.drawRoundedRect(bx, by, bar_w, bh, 1, 1)

        text_color = QColor(200, 240, 245, 220) if is_ai else QColor(255, 255, 255, 220)
        painter.setPen(QPen(text_color))
        painter.drawText(x0 + bars_w + content_gap, text_y, label)

    def _draw_processing(self, painter: QPainter, w: int, h: int) -> None:
        arc_d = 14
        arc_r = arc_d // 2

        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        fm = painter.fontMetrics()

        # Center the [arc  gap  label] group horizontally in the pill
        content_gap = 8
        label = "Processing…"
        x0 = max(8, (w - arc_d - content_gap - fm.horizontalAdvance(label)) // 2)
        cx = x0 + arc_r
        cy = h // 2
        rect = QRectF(cx - arc_r, cy - arc_r, arc_d, arc_d)

        # Faint periwinkle track ring
        track_pen = QPen(QColor(168, 178, 239, 40), 2.0)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(rect, 0, 360 * 16)

        # Periwinkle spinning arc
        arc_pen = QPen(QColor(168, 178, 239, 210), 2.0)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.drawArc(rect, int(-self._spinner_angle * 16), int(270 * 16))

        text_y = (h + fm.ascent() - fm.descent()) // 2
        painter.setPen(QPen(QColor(200, 200, 200, 200)))
        painter.drawText(x0 + arc_d + content_gap, text_y, label)
