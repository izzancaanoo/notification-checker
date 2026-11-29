"""Diálogo «Nueva versión disponible»: novedades, instalar y reiniciar, o saltar la versión."""

from __future__ import annotations

import shutil

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout,
)

from .. import __version__, updater
from ..workers import TaskRunner
from .widgets import label

SKIP, LATER, RESTART = 2, 3, 4  # códigos de resultado además de Accepted/Rejected


class _Progress(QObject):
    changed = Signal(int, int)


def _button(text: str, name: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    return b


class UpdateDialog(QDialog):
    """Termina con `SKIP`, `LATER` o `RESTART` (instalada; hay que reiniciar)."""

    def __init__(self, release: updater.Release, method: str, icon_path: str, parent=None) -> None:
        super().__init__(parent)
        self.release, self.method = release, method
        self.asset = updater.pick_asset(release, method)
        self.auto = updater.can_install(release, method)
        self.runner = TaskRunner(self)
        self._busy = False

        self.setObjectName("wizard")
        self.setWindowTitle("Nueva versión disponible")
        self.setModal(True)
        self.resize(620, 560)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 22)
        lay.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(14)
        logo = QLabel()
        logo.setPixmap(QPixmap(icon_path).scaled(52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(logo, 0, Qt.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        titles.addWidget(label("Nueva versión disponible", "wizardTitle"))
        titles.addWidget(label(f"Versión {release.version} · tienes la {__version__}", "muted"))
        head.addLayout(titles, 1)
        lay.addLayout(head)

        lay.addWidget(label("Novedades", "sectionTitle"))
        notes = QTextBrowser()
        notes.setObjectName("updateNotes")
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(updater.clean_notes(release.notes) or "_Sin notas para esta versión._")
        lay.addWidget(notes, 1)

        self.status = label("", "small", wrap=True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setObjectName("updateBar")
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.hide()
        lay.addWidget(self.bar)
        if not self.auto:
            self.status.setText(self._manual_hint())

        row = QHBoxLayout()
        row.setSpacing(10)
        self.skip_btn = _button("Saltar esta versión", "ghost")
        self.skip_btn.clicked.connect(lambda: self.done(SKIP))
        row.addWidget(self.skip_btn)
        row.addStretch(1)
        self.later_btn = _button("Ahora no", "ghost")
        self.later_btn.clicked.connect(lambda: self.done(LATER))
        row.addWidget(self.later_btn)
        self.main_btn = _button("Descargar e instalar" if self.auto else "Abrir en GitHub", "primary")
        self.main_btn.setDefault(True)
        self.main_btn.clicked.connect(self._install if self.auto else self._open_page)
        row.addWidget(self.main_btn)
        lay.addLayout(row)

        self._progress = _Progress(self)
        self._progress.changed.connect(self._on_progress)

    # ---------------------------------------------------------------- ayudas
    def _manual_hint(self) -> str:
        if self.method == "source":
            return ("Estás usando la app desde el código fuente: actualiza con «git pull» "
                    "o descarga la nueva versión desde GitHub.")
        if self.method == "pacman" and self.asset and not shutil.which("pkexec"):
            return "Falta «pkexec» (polkit) para instalar el paquete: descárgalo desde GitHub."
        return "Esta versión no trae un archivo instalable para tu sistema: descárgala desde GitHub."

    def _open_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.release.page))
        self.done(LATER)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for b in (self.skip_btn, self.later_btn, self.main_btn):
            b.setEnabled(not busy)
        self.bar.setVisible(busy)

    # ------------------------------------------------------------ instalar
    def _install(self) -> None:
        self._set_busy(True)
        self.bar.setRange(0, 0)
        self.status.setText(f"Descargando {self.asset.name}…")
        emit = self._progress.changed.emit
        self.runner.run(lambda: updater.download(self.asset, emit), self._downloaded, self._failed)

    def _on_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))
            self.status.setText(f"Descargando… {done / 1_048_576:.1f} de {total / 1_048_576:.1f} MB")

    def _downloaded(self, path) -> None:
        self.bar.setRange(0, 0)
        self.status.setText("Instalando… " + ("el sistema te pedirá tu contraseña."
                                             if self.method == "pacman" else ""))
        self.runner.run(lambda: updater.install(path, self.method), self._installed, self._failed)

    def _installed(self, _result) -> None:
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.status.setText("Actualización instalada. Reiniciando…")
        self.done(RESTART)

    def _failed(self, exc: Exception) -> None:
        self._set_busy(False)
        self.status.setObjectName("error")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(str(exc))
        self.main_btn.setText("Reintentar")

    # No se puede cerrar a mitad de la instalación.
    def reject(self) -> None:
        if not self._busy:
            self.done(LATER)

    def closeEvent(self, event) -> None:
        if self._busy:
            event.ignore()
        else:
            super().closeEvent(event)
