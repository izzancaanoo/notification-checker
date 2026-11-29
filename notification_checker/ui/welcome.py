"""Animación de bienvenida «Hola, <cuenta>» a pantalla completa sobre la ventana.

Si se le pide (`wait_for_result`), mientras se anima la app busca notificaciones nuevas y el
subtítulo pasa de «Buscando notificaciones nuevas…» al resultado («Tienes 3 notificaciones
nuevas…»). Espera un máximo de `MAX_WAIT_MS` a ese resultado antes de desaparecer.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    Property, QElapsedTimer, QEasingCurve, QEvent, QObject, QPointF, QPropertyAnimation,
    QRectF, QSequentialAnimationGroup, Qt, QTimer, Signal,
)
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QRadialGradient
from PySide6.QtWidgets import QWidget

from .theme import C


def _clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def _ease_out(v: float) -> float:
    return 1 - (1 - v) ** 3


MAX_WAIT_MS = 10_000   # lo más que se alarga la intro esperando el recuento
READ_RESULT_MS = 2200  # tiempo para leer el resultado antes de desaparecer


class WelcomeOverlay(QWidget):
    finished = Signal()

    def __init__(self, parent: QWidget, name: str, subtitle: str,
                 wait_for_result: bool = False) -> None:
        super().__init__(parent)
        self.name = name.strip()
        self.subtitle = subtitle
        self.detail = ""
        self._searching = wait_for_result   # puntos animados en el subtítulo
        self._waiting = False               # animación terminada, esperando el resultado
        self._result_clock = QElapsedTimer()
        self._wait_timer = QTimer(self)
        self._wait_timer.setSingleShot(True)
        self._wait_timer.timeout.connect(self._fade_out)
        self._reveal = 0.0
        self._fade = 1.0
        self._t = 0.0
        self._closing = False
        self.setCursor(Qt.PointingHandCursor)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)

        reveal = QPropertyAnimation(self, b"reveal", self)
        reveal.setDuration(1700)
        reveal.setStartValue(0.0)
        reveal.setEndValue(1.0)
        reveal.setEasingCurve(QEasingCurve.InOutSine)
        fade = QPropertyAnimation(self, b"fade", self)
        fade.setDuration(750)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.InOutQuad)
        self._fade_anim = fade
        fade.finished.connect(self._finish)
        self._group = QSequentialAnimationGroup(self)
        self._group.addAnimation(reveal)
        self._group.addPause(1400)
        self._group.finished.connect(self._hold)

        self._glow = QPropertyAnimation(self, b"t", self)
        self._glow.setDuration(9000)
        self._glow.setStartValue(0.0)
        self._glow.setEndValue(1.0)
        self._glow.setLoopCount(-1)

    # ---------------------------------------------------------- propiedades
    def _get_reveal(self) -> float:
        return self._reveal

    def _set_reveal(self, v: float) -> None:
        self._reveal = v
        self.update()

    def _get_fade(self) -> float:
        return self._fade

    def _set_fade(self, v: float) -> None:
        self._fade = v
        self.update()

    def _get_t(self) -> float:
        return self._t

    def _set_t(self, v: float) -> None:
        self._t = v
        self.update()

    reveal = Property(float, _get_reveal, _set_reveal)
    fade = Property(float, _get_fade, _set_fade)
    t = Property(float, _get_t, _set_t)

    # ------------------------------------------------------------- control
    def start(self) -> None:
        self.show()
        self.raise_()
        self._glow.start()
        self._group.start()

    def set_result(self, text: str, detail: str = "") -> None:
        """Muestra el recuento de notificaciones nuevas en lugar de «Buscando…»."""
        self.subtitle, self.detail = text, detail
        self._searching = False
        self._result_clock.start()
        self.update()
        if self._waiting:
            self._wait_timer.start(READ_RESULT_MS)

    def _hold(self) -> None:
        """Fin de la animación: espera al resultado si aún no ha llegado, o deja leerlo."""
        if self._searching:
            self._waiting = True
            self._wait_timer.start(MAX_WAIT_MS)
        elif self._result_clock.isValid() and self._result_clock.elapsed() < READ_RESULT_MS:
            self._waiting = True
            self._wait_timer.start(READ_RESULT_MS - self._result_clock.elapsed())
        else:
            self._fade_out()

    def _fade_out(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._fade_anim.start()

    def skip(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._group.stop()
        self._wait_timer.stop()
        quick = QPropertyAnimation(self, b"fade", self)
        quick.setDuration(320)
        quick.setStartValue(self._fade)
        quick.setEndValue(0.0)
        quick.finished.connect(self._finish)
        quick.start()

    def _finish(self) -> None:
        self._glow.stop()
        if self.parentWidget():
            self.parentWidget().removeEventFilter(self)
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def mousePressEvent(self, _event) -> None:
        self.skip()

    def keyPressEvent(self, _event) -> None:
        self.skip()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    # ---------------------------------------------------------------- pintar
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, h = float(self.width()), float(self.height())
        p.setOpacity(self._fade)
        p.fillRect(self.rect(), QColor(C["bg"]))

        # Orbes de luz que flotan despacio.
        phase = self._t * 2 * math.pi
        intensity = 0.25 + 0.75 * _clamp(self._reveal * 1.4)
        for cx, cy, rad, color, off, alpha in (
            (0.30, 0.38, 0.55, "#8b5cf6", 0.0, 0.34),
            (0.72, 0.62, 0.50, "#ec4899", 2.1, 0.26),
            (0.58, 0.18, 0.38, "#22d3ee", 4.2, 0.16),
        ):
            x = w * (cx + 0.06 * math.cos(phase + off))
            y = h * (cy + 0.06 * math.sin(phase * 1.3 + off))
            r = max(w, h) * rad
            g = QRadialGradient(QPointF(x, y), r)
            c0 = QColor(color)
            c0.setAlphaF(alpha * intensity)
            c1 = QColor(color)
            c1.setAlpha(0)
            g.setColorAt(0, c0)
            g.setColorAt(1, c1)
            p.fillRect(self.rect(), g)

        prefix = "Hola, " if self.name else "Hola"
        full = prefix + self.name
        font = QFont(self.font())
        font.setWeight(QFont.Weight.ExtraBold)
        px = int(min(h * 0.12, 104))
        font.setPixelSize(px)
        fm = QFontMetricsF(font)
        while fm.horizontalAdvance(full) > w * 0.86 and px > 22:
            px -= 4
            font.setPixelSize(px)
            fm = QFontMetricsF(font)

        total = fm.horizontalAdvance(full)
        x0 = (w - total) / 2
        baseline = h * 0.46 + fm.capHeight() / 2
        name_x = x0 + fm.horizontalAdvance(prefix)
        name_w = max(1.0, fm.horizontalAdvance(self.name))

        grad = QLinearGradient(name_x, 0, name_x + name_w, 0)
        grad.setColorAt(0.0, QColor("#a78bfa"))
        grad.setColorAt(0.55, QColor("#f472b6"))
        grad.setColorAt(1.0, QColor("#fb923c"))
        name_brush = QBrush(grad)
        text_brush = QBrush(QColor(C["text"]))

        # Cada letra entra con retardo escalonado, subiendo y apareciendo.
        spread = 7.0
        progress = self._reveal * (len(full) + spread)
        for i, ch in enumerate(full):
            local = _clamp((progress - i) / spread)
            if local <= 0 or ch == " ":
                continue
            e = _ease_out(local)
            x = x0 + fm.horizontalAdvance(full[:i])
            path = QPainterPath()
            path.addText(QPointF(x, baseline + (1 - e) * px * 0.4), font, ch)
            p.setOpacity(self._fade * e)
            p.fillPath(path, name_brush if i >= len(prefix) else text_brush)

        # Subrayado degradado que crece bajo el nombre.
        if self.name:
            u = _ease_out(_clamp((self._reveal - 0.45) / 0.55))
            if u > 0:
                p.setOpacity(self._fade)
                bar_h = max(4.0, px * 0.06)
                bar = QRectF(name_x, baseline + px * 0.24, name_w * u, bar_h)
                p.setPen(Qt.NoPen)
                p.setBrush(name_brush)
                p.drawRoundedRect(bar, bar_h / 2, bar_h / 2)

        s = _clamp((self._reveal - 0.6) / 0.4)
        if s > 0 and self.subtitle:
            sub = QFont(self.font())
            sub_px = max(14, int(px * 0.2))
            sub.setPixelSize(sub_px)
            text = self.subtitle
            if self._searching:
                text = text.rstrip("…. ") + "." * (1 + int(self._t * 9 * 2.5) % 3)
            else:
                sub.setWeight(QFont.Weight.DemiBold)
            p.setFont(sub)
            p.setOpacity(self._fade * s)
            p.setPen(QColor(C["muted"] if self._searching else C["text"]))
            top = baseline + px * 0.5 + (1 - s) * 12
            p.drawText(QRectF(0, top, w, px), Qt.AlignHCenter | Qt.AlignTop, text)
            if self.detail:
                small = QFont(self.font())
                small.setPixelSize(max(13, int(sub_px * 0.72)))
                p.setFont(small)
                p.setPen(QColor(C["muted"]))
                p.drawText(QRectF(0, top + sub_px * 1.7, w, px), Qt.AlignHCenter | Qt.AlignTop,
                           self.detail)

        p.setOpacity(self._fade * 0.6 * _clamp(self._reveal * 2 - 1))
        hint = QFont(self.font())
        hint.setPixelSize(12)
        p.setFont(hint)
        p.setPen(QColor(C["subtle"]))
        p.drawText(QRectF(0, h - 48, w, 24), Qt.AlignCenter, "Haz clic para continuar")
