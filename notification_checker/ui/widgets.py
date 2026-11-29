"""Componentes visuales reutilizables."""

from __future__ import annotations

import html
import re

from PySide6.QtCore import (
    QEasingCurve, QObject, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal,
)
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLayout,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from ..models import DailyStat, Notification
from . import icons
from .categories import Category
from .describe import describe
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
        src = describe(self.n).who.lstrip("@").strip()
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


def _clip(text: str, limit: int = 220) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def who_where_html(n: Notification) -> str:
    """Segunda línea de la tarjeta: «De <b>Ana</b> · en «Grupo»»."""
    d = describe(n)
    parts = []
    if d.who:
        parts.append(f"De <b style='color:{C['text']}'>{html.escape(_clip(d.who, 120))}</b>")
    if d.where:
        parts.append(html.escape(_clip(d.where, 90)))
    return f"<span style='color:{C['text_soft']}'>{' · '.join(parts)}</span>" if parts else ""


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
        desc = describe(notification)
        title = label(_clip(desc.headline, 160), "notifTitle", wrap=True)
        title.setAttribute(Qt.WA_TransparentForMouseEvents)
        col.addWidget(title)
        sub_html = who_where_html(notification)
        if sub_html:
            sub = QLabel(sub_html)
            sub.setObjectName("notifWho")
            sub.setTextFormat(Qt.RichText)
            sub.setWordWrap(True)
            sub.setAttribute(Qt.WA_TransparentForMouseEvents)
            col.addWidget(sub)
        if desc.quote:
            text = _clip(desc.quote)
            b = label(f"«{text}»" if desc.quoted and not text.startswith("«") else text,
                      "notifBody", wrap=True)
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
        when_style = f"color:{C['muted']}" if read else f"color:{C['link']}; font-weight:700"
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


class FlowLayout(QLayout):
    """Coloca los widgets en fila y pasa a la línea siguiente cuando no caben."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 8) -> None:
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._layout(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect) -> None:
        super().setGeometry(rect)
        self._layout(rect, apply=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _layout(self, rect, apply: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            if item.widget() and item.widget().isHidden():
                continue
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + self._spacing, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()


class KindDot(QWidget):
    """Círculo de color con el icono de una categoría."""

    def __init__(self, color: str, glyph: str, size: int = 30, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._color = QColor(color)
        self._glyph = icons.pixmap(glyph, "#ffffff", int(size * 0.5), stroke=2.2)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(r)
        g = r.width() * 0.5
        p.drawPixmap(QRectF(r.center().x() - g / 2, r.center().y() - g / 2, g, g),
                     self._glyph, QRectF(self._glyph.rect()))


class CategoryHeader(QWidget):
    """Título de una sección de categoría: icono, nombre, recuento y «sin leer»."""

    def __init__(self, cat: Category, total: int, unread: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(KindDot(cat.color, cat.icon, 28))
        lay.addWidget(label(cat.name, "catTitle"))
        lay.addWidget(label(str(total), "catCount"))
        if unread:
            lay.addWidget(label(f"{unread} sin leer", "catUnread"))
        lay.addStretch(1)
        self.setToolTip(cat.hint)


class CategoryTile(QFrame):
    """Tarjeta pulsable del resumen por categorías de la pantalla de inicio."""

    clicked = Signal(str)

    def __init__(self, cat: Category, total: int, unread: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = cat.key
        self.setObjectName("catTile")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(cat.hint)
        self.setFixedSize(176, 84)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        lay.addWidget(KindDot(cat.color, cat.icon, 34), 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(fmt_num(unread if unread else total), "catTileValue"))
        col.addWidget(label(cat.short, "catTileName"))
        col.addWidget(label("sin leer" if unread else "en total", "catTileSub"))
        lay.addLayout(col, 1)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.key)
        super().mouseReleaseEvent(event)
