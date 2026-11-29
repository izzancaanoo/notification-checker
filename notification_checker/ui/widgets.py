"""Componentes visuales reutilizables."""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from ..models import DailyStat, Notification
from . import icons
from .format import fmt_num, fmt_relative
from .theme import C, KIND_LABELS, KIND_STYLE, NETWORKS


def network_gradient(network: str, rect: QRectF) -> QLinearGradient:
    stops = NETWORKS[network]["grad"]
    g = QLinearGradient(rect.bottomLeft(), rect.topRight())
    for i, color in enumerate(stops):
        g.setColorAt(i / max(1, len(stops) - 1), QColor(color))
    return g


def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def soft_shadow(widget: QWidget, blur: int = 28, alpha: int = 90) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, 8)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)


class NetworkBadge(QWidget):
    """Cuadrado redondeado con el degradado de la red y sus iniciales."""

    def __init__(self, network: str, size: int = 28, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.network = network
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(network_gradient(self.network, r))
        p.drawRoundedRect(r, r.width() * 0.3, r.height() * 0.3)
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(max(8, int(r.height() * (0.5 if self.network == "facebook" else 0.38))))
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(r, Qt.AlignCenter, NETWORKS[self.network]["short"])


class Avatar(QWidget):
    """Avatar circular con anillo del color de la red; iniciales si no hay imagen."""

    def __init__(self, network: str, size: int = 48, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.network = network
        self._pix: QPixmap | None = None
        self._text = ""
        self.setFixedSize(size, size)

    def set_image(self, data: bytes | None) -> None:
        self._pix = None
        if data:
            img = QImage.fromData(data)
            if not img.isNull():
                self._pix = QPixmap.fromImage(img)
        self.update()

    def set_text(self, text: str) -> None:
        self._text = (text or "?").lstrip("@")[:1].upper()
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        outer = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(network_gradient(self.network, outer), 2.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(outer)
        inner = outer.adjusted(4, 4, -4, -4)
        path = QPainterPath()
        path.addEllipse(inner)
        p.setClipPath(path)
        if self._pix:
            dpr = self.devicePixelRatioF()
            target = inner.size().toSize() * dpr
            scaled = self._pix.scaled(target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(dpr)
            sw, sh = scaled.width() / dpr, scaled.height() / dpr
            p.drawPixmap(QRectF(inner.center().x() - sw / 2, inner.center().y() - sh / 2, sw, sh),
                         scaled, QRectF(scaled.rect()))
        else:
            p.fillPath(path, QColor(C["surface2"]))
            font = QFont(self.font())
            font.setBold(True)
            font.setPixelSize(int(inner.height() * 0.42))
            p.setFont(font)
            p.setPen(QColor(C["text"]))
            p.drawText(inner, Qt.AlignCenter, self._text or "?")


class StatPill(QFrame):
    """Píldora de la cabecera: visitas de las últimas 24 h de una red."""

    clicked = Signal(str)

    def __init__(self, network: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.network = network
        self.setObjectName("pill")
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 7, 16, 7)
        lay.setSpacing(10)
        lay.addWidget(NetworkBadge(network, 28))
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = label("—", "pillValue")
        self.caption = label("Sin conectar", "pillCaption")
        col.addWidget(self.value)
        col.addWidget(self.caption)
        lay.addLayout(col)

    def mousePressEvent(self, event) -> None:
        self.clicked.emit(self.network)
        super().mousePressEvent(event)

    def set_state(self, stat: DailyStat | None, connected: bool, loading: bool = False,
                  error: str = "") -> None:
        name = NETWORKS[self.network]["name"]
        tip = name
        if not connected:
            value, caption = "—", "Sin conectar"
            tip += "\nConecta la cuenta en «Cuentas»."
        elif stat is not None and stat.value is not None:
            value = ("≈ " if stat.approximate else "") + fmt_num(stat.value)
            caption = "visitas · 24 h"
            tip += f"\n{stat.label}" + (f"\n{stat.note}" if stat.note else "")
        elif loading:
            value, caption = "···", "Actualizando"
        else:
            value, caption = "—", "Sin datos"
            if stat is not None and stat.note:
                tip += f"\n{stat.note}"
        if error:
            caption = "Error"
            tip += f"\n⚠ {error}"
        self.value.setText(value)
        self.caption.setText(caption)
        self.caption.setStyleSheet(f"color: {C['danger']};" if error else "")
        self.setToolTip(tip)


class UnreadDot(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(10, 10)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, 10, 10)
        g.setColorAt(0, QColor(C["accent"]))
        g.setColorAt(1, QColor(C["accent2"]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QRectF(1, 1, 8, 8))


class ImageCache(QObject):
    """Descarga y guarda en memoria las fotos de perfil de las notificaciones."""

    def __init__(self) -> None:
        super().__init__()
        self._nam = QNetworkAccessManager(self)
        self._cache: dict[str, QPixmap | None] = {}
        self._waiting: dict[str, list] = {}

    def get(self, url: str, callback) -> None:
        if not url.startswith("https://"):
            return
        if url in self._cache:
            callback(self._cache[url])
            return
        first = url not in self._waiting
        self._waiting.setdefault(url, []).append(callback)
        if first:
            reply = self._nam.get(QNetworkRequest(QUrl(url)))
            reply.finished.connect(lambda r=reply, u=url: self._done(u, r))

    def _done(self, url: str, reply) -> None:
        pix = None
        if reply.error() == QNetworkReply.NoError:
            img = QImage.fromData(bytes(reply.readAll()))
            if not img.isNull():
                pix = QPixmap.fromImage(img)
        reply.deleteLater()
        self._cache[url] = pix
        for cb in self._waiting.pop(url, []):
            try:
                cb(pix)
            except RuntimeError:  # la tarjeta ya no existe
                pass


_IMAGES: ImageCache | None = None


def image_cache() -> ImageCache:
    global _IMAGES
    if _IMAGES is None:
        _IMAGES = ImageCache()
    return _IMAGES


class NotifAvatar(QWidget):
    """Foto (o iniciales) con un distintivo redondo del tipo de notificación, estilo Facebook."""

    def __init__(self, n: Notification, size: int = 52, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.n = n
        self.setFixedSize(size, size)
        self._pix: QPixmap | None = None
        color, glyph = KIND_STYLE.get(n.kind, KIND_STYLE["activity"])
        self._kind_color = QColor(color)
        self._glyph = icons.pixmap(glyph, "#ffffff", 12, stroke=2.4)
        if n.image_url:
            image_cache().get(n.image_url, self._loaded)

    def _loaded(self, pix: QPixmap | None) -> None:
        self._pix = pix
        self.update()

    def _initials(self) -> str:
        src = (self.n.actor or "").lstrip("@").strip()
        if not src:
            return NETWORKS[self.n.network]["short"]
        parts = [p for p in re.split(r"[\s,]+", src) if p[:1].isalpha()]
        return "".join(p[0] for p in parts[:2]).upper() or src[:1].upper()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        s = float(self.width())
        circle = QRectF(0, 0, s - 4, s - 4)
        path = QPainterPath()
        path.addEllipse(circle)
        p.save()
        p.setClipPath(path)
        if self._pix:
            dpr = self.devicePixelRatioF()
            scaled = self._pix.scaled(circle.size().toSize() * dpr, Qt.KeepAspectRatioByExpanding,
                                      Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(dpr)
            p.drawPixmap(circle.topLeft(), scaled)
        else:
            p.fillPath(path, network_gradient(self.n.network, circle))
            font = QFont(self.font())
            font.setBold(True)
            font.setPixelSize(int(circle.height() * 0.34))
            p.setFont(font)
            p.setPen(QColor("white"))
            p.drawText(circle, Qt.AlignCenter, self._initials())
        p.restore()

        # Distintivo del tipo (comentario, mención…) con aro del color de la tarjeta.
        b = 22.0
        badge = QRectF(s - b, s - b, b, b)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["surface"]))
        p.drawEllipse(badge)
        p.setBrush(self._kind_color)
        p.drawEllipse(badge.adjusted(2.5, 2.5, -2.5, -2.5))
        p.drawPixmap(QRectF(badge.center().x() - 6, badge.center().y() - 6, 12, 12),
                     self._glyph, QRectF(self._glyph.rect()))


def rich_title(n: Notification) -> str:
    """Título con el autor y el grupo en negrita, como en Facebook."""
    title = n.title
    actor = n.actor or (title.split(" ", 1)[0] if title.startswith("@") else "")
    if not actor and not n.highlight:
        return f"<span style='color:{C['text']}; font-weight:700'>{html.escape(title)}</span>"
    out = html.escape(title)
    for part in (actor, n.highlight):
        if part and part in title:
            esc = html.escape(part)
            out = out.replace(esc, f"<b style='color:{C['text']}'>{esc}</b>", 1)
    return f"<span style='color:{C['text_soft']}'>{out}</span>"


class NotificationCard(QFrame):
    clicked = Signal(object)

    def __init__(self, notification: Notification, read: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.notification = notification
        self.setObjectName("notifCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 16, 12)
        lay.setSpacing(14)
        lay.addWidget(NotifAvatar(notification, 52), 0, Qt.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(3)
        title = QLabel(rich_title(notification))
        title.setObjectName("notifTitle")
        title.setTextFormat(Qt.RichText)
        title.setWordWrap(True)
        title.setAttribute(Qt.WA_TransparentForMouseEvents)
        col.addWidget(title)
        body = (notification.body or "").strip().replace("\n", " ")
        if body:
            if len(body) > 220:
                body = body[:217].rstrip() + "…"
            b = label(body, "notifBody", wrap=True)
            b.setAttribute(Qt.WA_TransparentForMouseEvents)
            col.addWidget(b)
        self.meta = QLabel()
        self.meta.setTextFormat(Qt.RichText)
        self.meta.setAttribute(Qt.WA_TransparentForMouseEvents)
        col.addWidget(self.meta)
        lay.addLayout(col, 1)

        self.dot = UnreadDot()
        lay.addWidget(self.dot, 0, Qt.AlignVCenter)
        self.set_read(read)

    def _meta_html(self, read: bool) -> str:
        n = self.notification
        when = html.escape(fmt_relative(n.timestamp))
        when_style = f"color:{C['muted']}" if read else "color:#a78bfa; font-weight:700"
        extra = [NETWORKS[n.network]["name"]]
        if n.id.startswith("fbw:"):
            extra.append("Perfil y grupos")
        kind = KIND_LABELS.get(n.kind)
        if kind:
            extra.append(kind)
        rest = html.escape(" · ".join(extra))
        return (f"<span style='font-size:12px'><span style='{when_style}'>{when}</span>"
                f"<span style='color:{C['subtle']}'> · {rest}</span></span>")

    def set_read(self, read: bool) -> None:
        self.dot.setVisible(not read)
        self.meta.setText(self._meta_html(read))
        self.setProperty("unread", not read)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.notification)
        super().mouseReleaseEvent(event)


class MiniStat(QWidget):
    def __init__(self, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        self.value = label("—", "statValue")
        lay.addWidget(self.value)
        lay.addWidget(label(caption, "statLabel"))

    def set_value(self, text: str) -> None:
        self.value.setText(text)


class NavButton(QPushButton):
    def __init__(self, text: str, icon, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("navButton")
        self.setCheckable(True)
        self.setIcon(icon)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(44)
        self.badge = label("", "navBadge")
        self.badge.setParent(self)
        self.badge.setFixedHeight(18)
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.hide()

    def set_count(self, count: int) -> None:
        self.badge.setText(str(count) if count < 100 else "99+")
        self.badge.setVisible(count > 0)
        self.badge.adjustSize()
        self.badge.setFixedWidth(max(18, self.badge.sizeHint().width()))
        self._place_badge()

    def _place_badge(self) -> None:
        self.badge.move(self.width() - self.badge.width() - 12, (self.height() - self.badge.height()) // 2)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_badge()


class Toast(QLabel):
    """Aviso flotante en la parte inferior de la ventana."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setWordWrap(True)
        self.setMaximumWidth(520)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(220)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._fade_out)
        self._fading = False
        self._anim.finished.connect(self._anim_done)
        self.hide()

    def _anim_done(self) -> None:
        if self._fading:
            self.hide()

    def show_message(self, text: str, kind: str = "info") -> None:
        color = {"error": C["danger"], "ok": C["success"]}.get(kind, C["text"])
        self.setStyleSheet(f"color: {color};")
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        self.move(QPoint((parent.width() - self.width()) // 2, parent.height() - self.height() - 28))
        self.show()
        self.raise_()
        self._fading = False
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity() if self.isVisible() else 0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()
        self._timer.start(4500 if kind == "error" else 3000)

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._fading = True
        self._anim.start()
