"""Asistente paso a paso para crear (una sola vez) las apps de desarrollador."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QPushButton,
    QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from ..net import InvalidCredentials
from . import icons
from .theme import C
from .widgets import NetworkBadge, label


def button(text: str, name: str = "ghost") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    return b


def copy_row(value: str) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    edit = QLineEdit(value)
    edit.setReadOnly(True)
    edit.setCursorPosition(0)
    h.addWidget(edit, 1)
    btn = button("Copiar")
    btn.setIcon(icons.icon("copy", C["text"]))

    def do_copy() -> None:
        QGuiApplication.clipboard().setText(value)
        btn.setText("¡Copiado!")
        QTimer.singleShot(1400, lambda: btn.setText("Copiar"))

    btn.clicked.connect(do_copy)
    h.addWidget(btn)
    return w


# ===================================================================== pasos
class Step(QWidget):
    """Un paso del asistente. `changed` se emite cuando cambia `complete()`."""

    changed = Signal()

    def __init__(self, title: str, rail: str) -> None:
        super().__init__()
        self.title, self.rail = title, rail
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 8, 0)
        self.lay.setSpacing(14)
        self.lay.addWidget(label(title, "wizardTitle", wrap=True))

    def complete(self) -> bool:
        return True

    def entered(self) -> None:
        pass

    # ---- helpers de contenido
    def text(self, html: str, name: str = "muted") -> None:
        lbl = label(html, name, wrap=True)
        lbl.setTextFormat(Qt.RichText)
        lbl.setOpenExternalLinks(True)
        self.lay.addWidget(lbl)

    def instructions(self, items: list[str]) -> None:
        box = QFrame(objectName="card")
        grid = QGridLayout(box)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(1, 1)
        for i, item in enumerate(items):
            num = label(str(i + 1), "stepNum")
            num.setFixedSize(24, 24)
            num.setAlignment(Qt.AlignCenter)
            grid.addWidget(num, i, 0, Qt.AlignTop)
            txt = label(item, wrap=True)
            txt.setTextFormat(Qt.RichText)
            txt.setOpenExternalLinks(True)
            grid.addWidget(txt, i, 1)
        self.lay.addWidget(box)

    def open_button(self, text: str, url: str | Callable[[], str]) -> QPushButton:
        b = button(f"{text}  ↗", "primary")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url() if callable(url) else url)))
        self.lay.addWidget(b, 0, Qt.AlignLeft)
        return b

    def copy(self, caption: str, value: str) -> None:
        self.lay.addWidget(label(caption, "small"))
        self.lay.addWidget(copy_row(value))

    def finish(self) -> None:
        self.lay.addStretch(1)


class ChecklistStep(Step):
    def __init__(self, title: str, rail: str, items: list[str], confirm: str) -> None:
        super().__init__(title, rail)
        self.instructions(items)
        self.check = QCheckBox(confirm)
        self.check.setCursor(Qt.PointingHandCursor)
        self.check.toggled.connect(self.changed)
        self.lay.addWidget(self.check)

    def complete(self) -> bool:
        return self.check.isChecked()


class KeysStep(Step):
    """Campos para las claves con verificación automática contra la API."""

    def __init__(self, title: str, rail: str, fields: list[tuple[str, str, str, bool]],
                 verify: Callable[[dict], str], runner, on_verified: Callable[[dict], None]) -> None:
        super().__init__(title, rail)
        self._verify_fn, self._runner, self._on_verified = verify, runner, on_verified
        self._ok = False
        self._seq = 0
        self.fields_box = QFrame(objectName="card")
        grid = QGridLayout(self.fields_box)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.edits: dict[str, QLineEdit] = {}
        for row, (key, caption, placeholder, secret) in enumerate(fields):
            grid.addWidget(label(caption, "small"), row, 0)
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            if secret:
                edit.setEchoMode(QLineEdit.Password)
            edit.textChanged.connect(self._edited)
            grid.addWidget(edit, row, 1)
            self.edits[key] = edit
        self.status = label("", "small", wrap=True)
        self._timer = QTimer(self, singleShot=True, interval=700)
        self._timer.timeout.connect(self._verify)

    def place_fields(self) -> None:
        """Llamar después de añadir las instrucciones para colocar campos y estado."""
        self.lay.addWidget(self.fields_box)
        self.lay.addWidget(self.status)

    def prefill(self, values: dict) -> None:
        for k, edit in self.edits.items():
            if values.get(k):
                edit.setText(values[k])

    def values(self) -> dict:
        return {k: e.text().strip() for k, e in self.edits.items()}

    def complete(self) -> bool:
        return self._ok

    def _set_status(self, text: str, color: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    def _edited(self) -> None:
        self._ok = False
        self._seq += 1
        self.changed.emit()
        if all(self.values().values()):
            self._set_status("Comprobando…", C["muted"])
            self._timer.start()
        else:
            self._set_status("", C["muted"])

    def _verify(self) -> None:
        seq, values = self._seq, self.values()

        def done(name: str) -> None:
            if seq != self._seq:
                return
            self._ok = True
            self._set_status(f"✓ Claves correctas · {name}", C["success"])
            self._on_verified(values)
            self.changed.emit()

        def failed(exc: Exception) -> None:
            if seq != self._seq:
                return
            if isinstance(exc, InvalidCredentials):
                self._set_status(f"✗ Las claves no son correctas. Revisa que las copiaste enteras. ({exc})",
                                 C["danger"])
                return
            # Error de red u otro: no bloqueamos al usuario.
            self._ok = True
            self._set_status(f"⚠ No se pudieron comprobar ({exc}). Puedes continuar.", C["warning"])
            self._on_verified(values)
            self.changed.emit()

        self._runner.run(lambda: self._verify_fn(values), done, failed)


class ConnectStep(Step):
    connect_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, title: str, rail: str, button_text: str) -> None:
        super().__init__(title, rail)
        self._done = False
        self._text = button_text
        self.btn = button(button_text, "primary")
        self.btn.setMinimumHeight(48)
        self.btn.clicked.connect(self.connect_requested)
        self.cancel = button("Cancelar")
        self.cancel.hide()
        self.cancel.clicked.connect(self.cancel_requested)
        row = QHBoxLayout()
        row.addWidget(self.btn)
        row.addWidget(self.cancel)
        row.addStretch(1)
        self._row = row
        self.status = label("", "small", wrap=True)
        self.status.setTextFormat(Qt.RichText)

    def place_button(self) -> None:
        self.lay.addLayout(self._row)
        self.lay.addWidget(self.status)

    def complete(self) -> bool:
        return self._done

    # interfaz común con las tarjetas de Cuentas
    def set_busy(self, busy: bool) -> None:
        self.btn.setEnabled(not busy)
        self.btn.setText("Esperando a que autorices en el navegador…" if busy else self._text)
        self.cancel.setVisible(busy)
        if busy:
            self.status.setText("")

    def show_error(self, text: str) -> None:
        if text:
            self.status.setText(f"✗ {text}")
            self.status.setStyleSheet(f"color: {C['danger']};")

    def set_success(self, text: str) -> None:
        self._done = True
        self.btn.hide()
        self.status.setText(f"✓ {text}")
        self.status.setStyleSheet(f"color: {C['success']}; font-size: 15px; font-weight: 700;")
        self.changed.emit()


# =================================================================== diálogo
class SetupWizard(QDialog):
    def __init__(self, parent: QWidget, title: str, networks: tuple[str, ...], steps: list[Step]) -> None:
        super().__init__(parent)
        self.setObjectName("wizard")
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(920, 640)
        self.steps = steps

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        rail = QFrame(objectName="wizardRail")
        rail.setFixedWidth(240)
        rv = QVBoxLayout(rail)
        rv.setContentsMargins(22, 26, 18, 22)
        rv.setSpacing(6)
        badges = QHBoxLayout()
        badges.setSpacing(6)
        for n in networks:
            badges.addWidget(NetworkBadge(n, 30))
        badges.addStretch(1)
        rv.addLayout(badges)
        rv.addSpacing(8)
        rv.addWidget(label(title, "sectionTitle", wrap=True))
        rv.addSpacing(16)
        self.rail_items = []
        for i, s in enumerate(steps):
            item = label(f"{i + 1}   {s.rail}", "railItem")
            self.rail_items.append(item)
            rv.addWidget(item)
        rv.addStretch(1)
        rv.addWidget(label("Solo hay que hacerlo una vez. Después, conectar es un clic.", "small", wrap=True))
        h.addWidget(rail)

        right = QVBoxLayout()
        right.setContentsMargins(34, 28, 30, 22)
        right.setSpacing(18)
        self.stack = QStackedWidget()
        for s in steps:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            s.setObjectName("scrollContent")
            area.setWidget(s)
            area.viewport().setAutoFillBackground(False)
            self.stack.addWidget(area)
            s.changed.connect(self._update)
        right.addWidget(self.stack, 1)

        nav = QHBoxLayout()
        self.back = button("← Atrás")
        self.back.clicked.connect(lambda: self._go(self._index - 1))
        self.next = button("Siguiente →", "primary")
        self.next.setMinimumWidth(150)
        self.next.clicked.connect(self._next)
        nav.addWidget(self.back)
        nav.addStretch(1)
        nav.addWidget(self.next)
        right.addLayout(nav)
        h.addLayout(right, 1)

        self._index = 0
        self._go(0)

    def start_at(self, index: int) -> None:
        self._go(index)

    def _go(self, index: int) -> None:
        self._index = max(0, min(index, len(self.steps) - 1))
        self.stack.setCurrentIndex(self._index)
        self.steps[self._index].entered()
        self._update()

    def _update(self) -> None:
        i = self._index
        step = self.steps[i]
        last = i == len(self.steps) - 1
        self.back.setVisible(i > 0)
        self.next.setText("Terminar ✓" if last else "Siguiente →")
        self.next.setEnabled(step.complete())
        for j, item in enumerate(self.rail_items):
            name = "railCurrent" if j == i else ("railDone" if j < i else "railItem")
            prefix = "✓" if j < i else str(j + 1)
            item.setText(f"{prefix}   {self.steps[j].rail}")
            if item.objectName() != name:
                item.setObjectName(name)
                item.style().unpolish(item)
                item.style().polish(item)

    def _next(self) -> None:
        if self._index == len(self.steps) - 1:
            self.accept()
        else:
            self._go(self._index + 1)
