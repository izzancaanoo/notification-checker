"""Ventana para iniciar sesión en Facebook (perfil personal) dentro de la app."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..facebook_web import LOGIN_URL
from .theme import C
from .widgets import NetworkBadge, label
from .wizard import button


class FacebookLoginDialog(QDialog):
    logged_in = Signal()

    def __init__(self, parent: QWidget, profile) -> None:
        super().__init__(parent)
        self.setObjectName("wizard")
        self.setWindowTitle("Iniciar sesión en Facebook")
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.resize(1040, 780)
        self._profile = profile
        self._done = False

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(NetworkBadge("facebook", 40))
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label("Inicia sesión en Facebook", "wizardTitle"))
        titles.addWidget(label("Con tu perfil personal. La sesión se guarda solo en este equipo y la app "
                               "la usa únicamente para leer tus notificaciones (perfil y grupos).",
                               "small", wrap=True))
        head.addLayout(titles, 1)
        self.status = label("", "small")
        head.addWidget(self.status, 0, Qt.AlignTop)
        v.addLayout(head)

        frame = QFrame(objectName="card")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(1, 1, 1, 1)
        self.view = QWebEngineView()
        self.page = QWebEnginePage(profile, self.view)
        self.view.setPage(self.page)
        fl.addWidget(self.view)
        v.addWidget(frame, 1)

        nav = QHBoxLayout()
        cancel = button("Cancelar")
        cancel.clicked.connect(self.reject)
        self.ok = button("Listo ✓", "primary")
        self.ok.setEnabled(False)
        self.ok.clicked.connect(self._finish)
        nav.addWidget(cancel)
        nav.addStretch(1)
        nav.addWidget(self.ok)
        v.addLayout(nav)

        profile.cookieStore().cookieAdded.connect(self._cookie)
        self.page.load(QUrl(LOGIN_URL))

    def _cookie(self, cookie) -> None:
        # «c_user» solo existe cuando hay una sesión iniciada.
        if self._done or bytes(cookie.name()) != b"c_user" or "facebook.com" not in cookie.domain():
            return
        self._done = True
        self.status.setText("✓ Sesión iniciada")
        self.status.setStyleSheet(f"color: {C['success']}; font-weight: 700;")
        self.ok.setEnabled(True)
        QTimer.singleShot(1500, self._finish)

    def _finish(self) -> None:
        if self.isVisible():
            self.logged_in.emit()
            self.accept()

    def done(self, result: int) -> None:
        try:
            self._profile.cookieStore().cookieAdded.disconnect(self._cookie)
        except (RuntimeError, TypeError):
            pass
        self.page.load(QUrl("about:blank"))
        super().done(result)
