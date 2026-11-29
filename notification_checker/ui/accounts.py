"""Vista «Cuentas»: un botón por plataforma."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from . import icons
from .theme import C
from .views import scroll_page
from .widgets import NetworkBadge, label
from .wizard import button


class ConnectCard(QFrame):
    connect_requested = Signal()
    setup_requested = Signal()
    cancel_requested = Signal()
    disconnect_requested = Signal()

    def __init__(self, networks: tuple[str, ...], title: str, subtitle: str, connect_text: str) -> None:
        super().__init__()
        self.setObjectName("card")
        self._connect_text = connect_text
        self._has_creds = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(8)
        for n in networks:
            head.addWidget(NetworkBadge(n, 40))
        head.addSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label(title, "sectionTitle"))
        titles.addWidget(label(subtitle, "small"))
        head.addLayout(titles, 1)
        self.status = label("", "small")
        head.addWidget(self.status, 0, Qt.AlignTop)
        lay.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.primary = button(connect_text, "primary")
        self.primary.setMinimumHeight(44)
        self.primary.clicked.connect(self._primary_clicked)
        self.cancel = button("Cancelar")
        self.cancel.hide()
        self.cancel.clicked.connect(self.cancel_requested)
        self.hint = label("", "small", wrap=True)
        self.reconfigure = button("Reconfigurar", "link")
        self.reconfigure.clicked.connect(self.setup_requested)
        self.disconnect = button("Desconectar")
        self.disconnect.clicked.connect(self.disconnect_requested)
        row.addWidget(self.primary)
        row.addWidget(self.cancel)
        row.addWidget(self.hint, 1)
        row.addWidget(self.reconfigure)
        row.addWidget(self.disconnect)
        lay.addLayout(row)

        self.error = label("", "error", wrap=True)
        self.error.hide()
        lay.addWidget(self.error)

    def _primary_clicked(self) -> None:
        self.show_error("")
        (self.connect_requested if self._has_creds else self.setup_requested).emit()

    def _label(self) -> str:
        return self._connect_text if self._has_creds else "Configurar y conectar"

    def update_mode(self, has_creds: bool, connected: bool, status: str) -> None:
        self._has_creds = has_creds
        self.status.setText(("● " if connected else "○ ") + status)
        self.status.setStyleSheet(f"color: {C['success'] if connected else C['muted']}; font-weight: 600;")
        if self.primary.isEnabled():
            self.primary.setText("Volver a conectar" if connected else self._label())
        self.primary.setObjectName("ghost" if connected else "primary")
        self.primary.style().unpolish(self.primary)
        self.primary.style().polish(self.primary)
        self.reconfigure.setVisible(has_creds)
        self.disconnect.setVisible(connected)
        if connected:
            self.hint.setText("")
        elif has_creds:
            self.hint.setText("Se abrirá el navegador para que inicies sesión.")
        else:
            self.hint.setText("Solo la primera vez: un asistente te guía paso a paso (unos 10 min).")

    # interfaz común con el paso «Conectar» del asistente
    def set_busy(self, busy: bool) -> None:
        self.primary.setEnabled(not busy)
        self.primary.setText("Esperando a que autorices en el navegador…" if busy else self._label())
        self.cancel.setVisible(busy)

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def set_success(self, _text: str) -> None:
        self.show_error("")


class WebConnectCard(ConnectCard):
    """Facebook personal: no necesita app de desarrollador, solo iniciar sesión."""

    def update_mode(self, has_creds: bool, connected: bool, status: str) -> None:
        super().update_mode(True, connected, status)
        self.reconfigure.hide()
        if connected:
            self.primary.setText("Volver a iniciar sesión")
            self.hint.setText("")
        else:
            self.hint.setText("Se abre Facebook dentro de la app. Tu sesión se guarda solo en este equipo.")

    def set_busy(self, busy: bool) -> None:
        pass


class AccountsView(QWidget):
    open_guide = Signal()

    def __init__(self, backend_name: str, store_error: str) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        area, lay = scroll_page()
        outer.addWidget(area)

        self.meta = ConnectCard(("facebook", "instagram"), "Facebook + Instagram",
                                "Tu Página de Facebook y tu cuenta profesional de Instagram",
                                "Conectar con Facebook")
        self.tiktok = ConnectCard(("tiktok",), "TikTok", "Tu perfil, estadísticas y vídeos",
                                  "Conectar con TikTok")
        self.fb_web = WebConnectCard(("facebook",), "Facebook personal · perfil y grupos",
                                     "Comentarios, respuestas y menciones de tu perfil y tus grupos",
                                     "Iniciar sesión en Facebook")
        lay.addWidget(self.meta)
        lay.addWidget(self.fb_web)
        lay.addWidget(self.tiktok)

        info = QFrame(objectName="card")
        ih = QHBoxLayout(info)
        ih.setContentsMargins(20, 14, 20, 14)
        ih.setSpacing(14)
        lock = label()
        self._lock, self._store_error = lock, store_error
        self.retheme()
        ih.addWidget(lock)
        txt = (f"Tus claves y tokens se guardan cifrados en el llavero del sistema ({backend_name})."
               if not store_error else f"Llavero no disponible: {store_error}")
        ih.addWidget(label(txt, "small" if not store_error else "error", wrap=True), 1)
        guide = button("Guía completa", "link")
        guide.clicked.connect(self.open_guide)
        ih.addWidget(guide)
        lay.addWidget(info)
        lay.addStretch(1)

    def retheme(self) -> None:
        ok = not self._store_error
        self._lock.setPixmap(icons.pixmap("lock", C["success"] if ok else C["danger"], 22))
