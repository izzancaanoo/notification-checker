"""Ventana principal: barra lateral, cabecera con visitas 24 h y vistas."""

from __future__ import annotations

import copy
from dataclasses import replace
import logging
import threading
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME
from ..models import NETWORKS, SYNC_VERSION, DailyStat, Notification, Profile, RefreshResult
from ..net import AuthError
from ..oauth import Cancelled
from ..providers.meta import MetaAuth, MetaProvider
from ..providers.tiktok import TikTokAuth, TikTokProvider
from .. import facebook_web
from ..storage import DATA_DIR, SecretStore, SecretStoreError, StateFile
from ..workers import TaskRunner
from . import icons
from .theme import C, NETWORKS as NET_INFO
from .accounts import AccountsView
from .setup_flows import build_meta_steps, build_tiktok_steps
from .views import DashboardView, NotificationsView
from .wizard import SetupWizard
from .welcome import WelcomeOverlay
from .widgets import NavButton, StatPill, Toast, label

log = logging.getLogger(__name__)

AUTO_REFRESH_MS = 10 * 60 * 1000
MAX_PER_NETWORK = 2000          # historial guardado por red
OLD_AS_READ = timedelta(days=7)  # en la importación inicial, lo más antiguo entra como leído
ASSETS = Path(__file__).resolve().parent.parent / "assets"
GUIDE_CANDIDATES = (
    Path(__file__).resolve().parents[2] / "docs" / "CONFIGURAR_APPS.md",
    Path("/usr/share/doc/notification-checker/CONFIGURAR_APPS.md"),
)


class MainWindow(QMainWindow):
    PAGES = (("home", "Inicio", "Tu resumen"),
             ("bell", "Notificaciones", "Comentarios, mensajes y menciones"),
             ("accounts", "Cuentas", "Conecta Instagram, Facebook y TikTok"))

    def __init__(self, store: SecretStore, state: StateFile) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1040, 680)
        self.store, self.state = store, state
        self.runner = TaskRunner(self)
        self.meta_auth, self.meta = MetaAuth(store), MetaProvider(store)
        self.tt_auth, self.tiktok = TikTokAuth(store), TikTokProvider(store)
        self._cancels: dict[str, threading.Event] = {}
        self._refreshing: set[str] = set()
        self._errors: dict[str, str] = {}

        d = state.data
        self.profiles = {n: Profile.from_dict(p) for n, p in (d.get("profiles") or {}).items()}
        self.stats = {n: DailyStat.from_dict(s) for n, s in (d.get("stats") or {}).items()}
        self.notifs = {n: [Notification.from_dict(x) for x in items]
                       for n, items in (d.get("notifications") or {}).items()}
        self.seen: set[str] = set(d.get("seen") or [])
        self.avatars = {n: state.load_avatar(n) for n in NETWORKS}

        self._wizard: SetupWizard | None = None
        self._profile = None  # perfil del navegador integrado (Facebook personal)
        self._fb = None
        self._build()
        self._render()

        self.timer = QTimer(self)
        self.timer.setInterval(AUTO_REFRESH_MS)
        self.timer.timeout.connect(self.refresh_all)
        self.timer.start()
        QShortcut(QKeySequence("F5"), self, activated=self.refresh_all)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.refresh_all)
        QTimer.singleShot(0, self._intro)

    # ================================================================ build
    def _build(self) -> None:
        root = QWidget(objectName="root")
        root.setAttribute(Qt.WA_StyledBackground, True)
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # --- barra lateral
        side = QFrame(objectName="sidebar")
        side.setFixedWidth(236)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(16, 22, 16, 18)
        sv.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(ASSETS / "icon.svg")).scaled(
            36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(logo)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        bt.addWidget(label("Notification", "brandTitle"))
        bt.addWidget(label("Checker", "brandSub"))
        brand.addLayout(bt, 1)
        sv.addLayout(brand)
        sv.addSpacing(22)

        self.nav_group = QButtonGroup(self)
        self.nav: list[NavButton] = []
        for i, (ic, text, _sub) in enumerate(self.PAGES):
            b = NavButton(text, icons.icon(ic))
            b.setIconSize(QSize(20, 20))
            b.clicked.connect(partial(self.go, i))
            self.nav_group.addButton(b, i)
            self.nav.append(b)
            sv.addWidget(b)
        sv.addStretch(1)
        self.updated = label("", "sideFooter", wrap=True)
        sv.addWidget(self.updated)
        h.addWidget(side)

        # --- contenido
        main = QWidget()
        mv = QVBoxLayout(main)
        mv.setContentsMargins(32, 24, 24, 0)
        mv.setSpacing(22)

        header = QHBoxLayout()
        header.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.page_title = label("", "pageTitle")
        self.page_sub = label("", "pageSubtitle")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_sub)
        header.addLayout(titles)
        header.addStretch(1)
        self.pills: dict[str, StatPill] = {}
        for n in NETWORKS:
            pill = StatPill(n)
            pill.clicked.connect(self._pill_clicked)
            self.pills[n] = pill
            header.addWidget(pill)
        self.refresh_btn = QPushButton(objectName="iconButton")
        self.refresh_btn.setIcon(icons.icon("refresh", C["text"]))
        self.refresh_btn.setIconSize(QSize(20, 20))
        self.refresh_btn.setFixedSize(50, 50)
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setToolTip("Actualizar (F5)")
        self.refresh_btn.clicked.connect(self.refresh_all)
        header.addWidget(self.refresh_btn)
        mv.addLayout(header)

        self.stack = QStackedWidget()
        self.dashboard = DashboardView()
        self.notifications_view = NotificationsView()
        self.accounts = AccountsView(store_backend(self.store), self.store.error)
        for w in (self.dashboard, self.notifications_view, self.accounts):
            self.stack.addWidget(w)
        mv.addWidget(self.stack, 1)
        h.addWidget(main, 1)

        self.dashboard.go_accounts.connect(lambda: self.go(2))
        self.dashboard.go_notifications.connect(lambda: self.go(1))
        self.dashboard.open_notification.connect(self.open_notification)
        self.notifications_view.open_notification.connect(self.open_notification)
        self.notifications_view.mark_all_read.connect(self.mark_all_read)
        self.accounts.open_guide.connect(self.open_guide)

        m, t = self.accounts.meta, self.accounts.tiktok
        m.connect_requested.connect(lambda: self._connect_meta(m))
        m.setup_requested.connect(self.open_meta_wizard)
        m.cancel_requested.connect(lambda: self._cancel("meta"))
        m.disconnect_requested.connect(self._disconnect_meta)
        t.connect_requested.connect(lambda: self._connect_tiktok(t))
        t.setup_requested.connect(self.open_tiktok_wizard)
        t.cancel_requested.connect(lambda: self._cancel("tiktok"))
        t.disconnect_requested.connect(self._disconnect_tiktok)
        w = self.accounts.fb_web
        w.connect_requested.connect(self.open_fb_login)
        w.setup_requested.connect(self.open_fb_login)
        w.disconnect_requested.connect(self._logout_fb_web)

        self.toast = Toast(self)
        self.go(0)

    def go(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.nav[index].setChecked(True)
        _ic, title, sub = self.PAGES[index]
        self.page_title.setText(title)
        self.page_sub.setText(sub)

    def _pill_clicked(self, network: str) -> None:
        self.go(0 if self.is_connected(network) else 2)

    # =============================================================== estado
    def is_connected(self, network: str) -> bool:
        if network == facebook_web.KEY:
            return bool(self._web_state().get("logged_in"))
        if network == "tiktok":
            return self.tiktok.is_connected()
        return self.meta.is_connected(network)

    def account_name(self) -> str:
        for n in ("instagram", "facebook", "tiktok"):
            p = self.profiles.get(n)
            if p and self.is_connected(n) and p.display_name:
                return p.display_name
        return ""

    def all_notifications(self) -> list[Notification]:
        items = [x for n, lst in self.notifs.items() if self.is_connected(n) for x in lst]
        items.sort(key=lambda x: x.timestamp, reverse=True)
        return items

    def _save(self) -> None:
        d = self.state.data
        d["profiles"] = {n: p.to_dict() for n, p in self.profiles.items()}
        d["stats"] = {n: s.to_dict() for n, s in self.stats.items()}
        d["notifications"] = {n: [x.to_dict() for x in lst[:MAX_PER_NETWORK]]
                              for n, lst in self.notifs.items()}
        known = {x.id for lst in self.notifs.values() for x in lst}
        self.seen &= known  # evita que la lista crezca sin límite
        d["seen"] = sorted(self.seen)
        self.state.save()

    def _render(self) -> None:
        connected = {n: self.is_connected(n) for n in NETWORKS}
        for n, pill in self.pills.items():
            pill.set_state(self.stats.get(n), connected[n], n in self._refreshing, self._errors.get(n, ""))
        items = self.all_notifications()
        unread = sum(1 for x in items if x.id not in self.seen)
        self.nav[1].set_count(unread)
        self.setWindowTitle(f"({unread}) {APP_NAME}" if unread else APP_NAME)
        self.dashboard.update_data(self.account_name(), connected, self.profiles, self.stats,
                                   self.avatars, items, self.seen)
        self.notifications_view.set_data(items, self.seen)
        last = self.state.data.get("last_update")
        self.updated.setText(f"Actualizado a las {last}" if last else "")

        meta = self.meta.secret()
        meta_creds = bool(meta.get("app_id") and meta.get("app_secret"))
        if meta.get("page_token"):
            ig = f" · IG @{meta['ig_username']}" if meta.get("ig_username") else " · sin Instagram vinculado"
            self.accounts.meta.update_mode(meta_creds, True, f"{meta.get('page_name', 'Página')}{ig}")
        else:
            self.accounts.meta.update_mode(meta_creds, False, "No conectado")
        tt = self.store.get("tiktok") or {}
        tt_creds = bool(tt.get("client_key") and tt.get("client_secret"))
        tp = self.profiles.get("tiktok")
        if connected["tiktok"]:
            self.accounts.tiktok.update_mode(tt_creds, True, tp.display_name if tp else "Conectado")
        else:
            self.accounts.tiktok.update_mode(tt_creds, False, "No conectado")
        web_on = self.is_connected(facebook_web.KEY)
        self.accounts.fb_web.update_mode(True, web_on, "Sesión iniciada" if web_on else "No conectado")
        if self._errors.get(facebook_web.KEY):
            self.accounts.fb_web.show_error(self._errors[facebook_web.KEY])

    # ================================================================ intro
    def _intro(self) -> None:
        name = self.account_name()
        sub = ("Tu resumen de Instagram, Facebook y TikTok" if any(self.is_connected(n) for n in NETWORKS)
               else "Conecta tus cuentas para empezar")
        self.welcome = WelcomeOverlay(self, name, sub)
        self.welcome.finished.connect(self._after_intro)
        self.welcome.start()
        self.refresh_all()

    def _after_intro(self) -> None:
        self.welcome = None
        if not self.store.available:
            QMessageBox.warning(
                self, "Llavero no disponible",
                f"{self.store.error}\n\nPara guardar los tokens de forma segura instala y arranca un "
                "proveedor de Secret Service, por ejemplo:\n\n  sudo pacman -S gnome-keyring\n\n"
                "(o kwallet en KDE) y vuelve a abrir la aplicación.",
            )
        elif not any(self.is_connected(n) for n in NETWORKS):
            self.go(2)

    # ============================================================== refresh
    def refresh_all(self) -> None:
        started, importing = False, []
        for n in NETWORKS:
            if not self.is_connected(n) or n in self._refreshing:
                continue
            self._refreshing.add(n)
            started = True
            provider = self.tiktok if n == "tiktok" else self.meta
            pstate = copy.deepcopy((self.state.data.get("providers") or {}).get(n) or {})
            if pstate.get("sync_version") != SYNC_VERSION:
                importing.append(NET_INFO[n]["name"])
            self.runner.run(partial(provider.refresh, n, pstate),
                            partial(self._refreshed, n), partial(self._refresh_failed, n))
        if self.is_connected(facebook_web.KEY) and facebook_web.KEY not in self._refreshing:
            source = self._fb_source()
            if source is not None:
                self._refreshing.add(facebook_web.KEY)
                started = True
                first = not self._web_state().get("synced")
                if first:
                    importing.append("Facebook (perfil y grupos)")
                source.refresh(deep=first)
        if importing:
            self.toast.show_message(
                f"Importando todas tus notificaciones de {', '.join(importing)}… "
                "la primera vez puede tardar un poco.")
        if started:
            self.refresh_btn.setEnabled(False)
            self._render()

    def _refresh_finished(self, network: str) -> None:
        self._refreshing.discard(network)
        if not self._refreshing:
            self.refresh_btn.setEnabled(True)
            self.state.data["last_update"] = datetime.now().strftime("%H:%M")
        self._save()
        self._render()

    def _refreshed(self, network: str, res: RefreshResult) -> None:
        if not self.is_connected(network):  # se desconectó mientras tanto
            self._refresh_finished(network)
            return
        self._errors.pop(network, None)
        self.profiles[network] = res.profile
        self.stats[network] = res.stat
        self.notifs[network] = merge_notifications(self.notifs.get(network, []), res.notifications)
        # Lo que haces tú (tus comentarios o mensajes) aparece, pero ya como leído.
        self.seen.update(x.id for x in res.notifications if x.kind.startswith("own_"))
        prev_dm = ((self.state.data.get("providers") or {}).get(network) or {}).get("dm_error")
        if res.state_update.get("dm_error") and not prev_dm:
            self.toast.show_message(
                "Instagram: no se pueden leer los mensajes directos. Añade el permiso "
                "instagram_manage_messages en tu app de Meta y vuelve a conectar.", "error")
        if res.state_update.get("first_sync"):
            # Importación inicial: todo aparece, pero lo antiguo no cuenta como «sin leer».
            cutoff = datetime.now().astimezone() - OLD_AS_READ
            old = [x.id for x in self.notifs[network] if x.timestamp < cutoff]
            self.seen.update(old)
            total = len(self.notifs[network])
            self.toast.show_message(
                f"{NET_INFO[network]['name']}: {total} notificaciones importadas", "ok")
        if res.avatar:
            self.avatars[network] = res.avatar
            self.state.save_avatar(network, res.avatar)
        providers = self.state.data.setdefault("providers", {})
        providers.setdefault(network, {}).update(res.state_update)
        self._refresh_finished(network)

    def _refresh_failed(self, network: str, exc: Exception) -> None:
        name = NET_INFO[network]["name"]
        self._errors[network] = str(exc)
        log.warning("Error actualizando %s: %s", network, exc)
        self.toast.show_message(f"{name}: {exc}", "error")
        if isinstance(exc, AuthError):
            self.go(2)
        self._refresh_finished(network)

    # ======================================================= notificaciones
    def open_notification(self, n: Notification) -> None:
        if n.url.startswith(("https://", "http://")):
            QDesktopServices.openUrl(QUrl(n.url))
        if n.id in self.seen:
            return
        self.seen.add(n.id)
        self._save()
        # Sin reconstruir las listas (pueden tener cientos de tarjetas).
        self.notifications_view.mark_read(n.id)
        self.dashboard.mark_read(n.id)
        unread = sum(1 for x in self.all_notifications() if x.id not in self.seen)
        self.nav[1].set_count(unread)
        self.setWindowTitle(f"({unread}) {APP_NAME}" if unread else APP_NAME)

    def mark_all_read(self) -> None:
        self.seen |= {x.id for x in self.all_notifications()}
        self._save()
        self._render()
        self.toast.show_message("Todo marcado como leído", "ok")

    def open_guide(self) -> None:
        for path in GUIDE_CANDIDATES:
            if path.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
                return
        QDesktopServices.openUrl(QUrl("https://developers.facebook.com/apps/"))

    # ============================================================== conexión
    def _guard_store(self) -> bool:
        if self.store.available:
            return True
        QMessageBox.critical(self, "Llavero no disponible",
                             f"{self.store.error}\n\nInstala gnome-keyring o kwallet para guardar los tokens.")
        return False

    def _cancel(self, key: str) -> None:
        ev = self._cancels.get(key)
        if ev:
            ev.set()

    def _start_auth(self, key: str, fn, on_done, target) -> None:
        """`target` es una tarjeta de Cuentas o el paso «Conectar» del asistente."""
        cancel = threading.Event()
        self._cancels[key] = cancel
        target.set_busy(True)
        target.show_error("")

        def done(result) -> None:
            target.set_busy(False)
            self._cancels.pop(key, None)
            self.raise_()
            self.activateWindow()
            try:
                msg = on_done(result)
            except SecretStoreError as exc:
                target.show_error(str(exc))
                return
            if msg:
                target.set_success(msg)

        def failed(exc: Exception) -> None:
            target.set_busy(False)
            self._cancels.pop(key, None)
            if not isinstance(exc, Cancelled):
                target.show_error(str(exc))

        self.runner.run(lambda: fn(cancel), done, failed)

    def _dialog_parent(self) -> QWidget:
        return self._wizard if self._wizard and self._wizard.isVisible() else self

    # ---- Meta
    def _connect_meta(self, target, config_id: str | None = None) -> None:
        if not self._guard_store():
            return
        s = self.store.get("meta") or {}
        if not (s.get("app_id") and s.get("app_secret")):
            self.open_meta_wizard()
            return
        if config_id is not None and config_id != s.get("config_id", ""):
            s["config_id"] = config_id
            self.store.set("meta", s)
        self._start_auth("meta", lambda cancel: self.meta_auth.login(
            s["app_id"], s["app_secret"], s.get("config_id", ""), cancel), self._meta_pages, target)

    def _meta_pages(self, result) -> str | None:
        secret, pages = result
        page = pages[0]
        if len(pages) > 1:
            names = [p.get("name", p["id"]) + (
                f"  ·  IG @{p['instagram_business_account'].get('username', '')}"
                if p.get("instagram_business_account") else "") for p in pages]
            choice, ok = QInputDialog.getItem(self._dialog_parent(), "Elige una Página",
                                              "¿Qué Página de Facebook quieres usar?", names, 0, False)
            if not ok:
                return None
            page = pages[names.index(choice)]
        saved = self.meta_auth.select_page(secret, page)
        for n in ("facebook", "instagram"):
            self._forget(n)
        missing = saved.pop("missing_scopes", None) or []
        if missing:
            self.store.set("meta", saved)
        msg = f"Conectado: {saved['page_name']}"
        if saved.get("ig_username"):
            msg += f" · Instagram @{saved['ig_username']}"
        else:
            msg += " (la Página no tiene una cuenta de Instagram profesional vinculada)"
        if missing:
            QMessageBox.warning(
                self._dialog_parent(), "Faltan permisos",
                "Facebook no ha concedido estos permisos:\n\n  " + "\n  ".join(missing) +
                "\n\nAñádelos en tu app de Meta (Casos de uso › Personalizar › Permisos) y vuelve a "
                "conectar. En la ventana de Facebook, pulsa «Editar configuración» y deja todo marcado.")
        self.toast.show_message(msg, "ok")
        self._render()
        self.refresh_all()
        return msg

    def open_meta_wizard(self) -> None:
        if not self._guard_store():
            return
        steps, keys, conn = build_meta_steps(
            self.runner,
            verify=lambda v: self.meta_auth.verify_app(v["app_id"], v["app_secret"]),
            on_verified=lambda v: self._save_creds("meta", "app_id", v),
            app_id=lambda: (self.store.get("meta") or {}).get("app_id", ""),
        )
        keys.prefill(self.store.get("meta") or {})
        conn.config.setText((self.store.get("meta") or {}).get("config_id", ""))
        conn.connect_requested.connect(lambda: self._connect_meta(conn, conn.config_id()))
        conn.cancel_requested.connect(lambda: self._cancel("meta"))
        self._show_wizard("Conectar Facebook + Instagram", ("facebook", "instagram"), steps, "meta")

    # ---- TikTok
    def _connect_tiktok(self, target) -> None:
        if not self._guard_store():
            return
        s = self.store.get("tiktok") or {}
        if not (s.get("client_key") and s.get("client_secret")):
            self.open_tiktok_wizard()
            return

        def done(_secret) -> str:
            self._forget("tiktok")
            self.toast.show_message("TikTok conectado", "ok")
            self._render()
            self.refresh_all()
            return "¡TikTok conectado!"

        self._start_auth("tiktok", lambda cancel: self.tt_auth.login(
            s["client_key"], s["client_secret"], cancel), done, target)

    def open_tiktok_wizard(self) -> None:
        if not self._guard_store():
            return
        steps, keys, conn = build_tiktok_steps(
            self.runner,
            verify=lambda v: self.tt_auth.verify_app(v["client_key"], v["client_secret"]),
            on_verified=lambda v: self._save_creds("tiktok", "client_key", v),
        )
        keys.prefill(self.store.get("tiktok") or {})
        conn.connect_requested.connect(lambda: self._connect_tiktok(conn))
        conn.cancel_requested.connect(lambda: self._cancel("tiktok"))
        self._show_wizard("Conectar TikTok", ("tiktok",), steps, "tiktok")

    # ---- común
    def _show_wizard(self, title: str, networks: tuple, steps, key: str) -> None:
        self._wizard = SetupWizard(self, title, networks, steps)
        self._wizard.rejected.connect(lambda: self._cancel(key))
        self._wizard.finished.connect(self._render)
        self._wizard.open()

    def _save_creds(self, key: str, id_field: str, values: dict) -> None:
        s = self.store.get(key) or {}
        if s.get(id_field) and s[id_field] != values[id_field]:
            # Otra app distinta: los tokens antiguos ya no sirven.
            s = {}
            for n in (("facebook", "instagram") if key == "meta" else ("tiktok",)):
                self._forget(n)
        s.update(values)
        try:
            self.store.set(key, s)
        except SecretStoreError as exc:
            self.toast.show_message(str(exc), "error")
        self._render()

    def _forget(self, network: str) -> None:
        for d in (self.profiles, self.stats, self.notifs, self._errors):
            d.pop(network, None)
        self.avatars[network] = None
        self.state.delete_avatar(network)
        (self.state.data.get("providers") or {}).pop(network, None)
        self._save()

    def _confirm_disconnect(self, what: str) -> bool:
        return QMessageBox.question(
            self, "Desconectar", f"¿Desconectar {what}? Se borrarán los tokens del llavero y "
            "se revocará el acceso. Tu App ID / Client key se conservan.",
        ) == QMessageBox.Yes

    def _disconnect_meta(self) -> None:
        if not self._confirm_disconnect("Facebook e Instagram"):
            return
        try:
            revoke = self.meta_auth.disconnect()
        except SecretStoreError as exc:
            self.accounts.meta.show_error(str(exc))
            return
        if revoke:
            self.runner.run(revoke)
        for n in ("facebook", "instagram"):
            self._forget(n)
        self._render()

    def _disconnect_tiktok(self) -> None:
        if not self._confirm_disconnect("TikTok"):
            return
        try:
            revoke = self.tt_auth.disconnect()
        except SecretStoreError as exc:
            self.accounts.tiktok.show_error(str(exc))
            return
        if revoke:
            self.runner.run(revoke)
        self._forget("tiktok")
        self._render()

    # ============================================ Facebook personal (navegador)
    def _web_state(self) -> dict:
        return self.state.data.setdefault("web", {}).setdefault("facebook", {})

    def _web_profile(self):
        if self._profile is None:
            try:
                self._profile = facebook_web.make_profile(DATA_DIR / "web", QApplication.instance())
            except ImportError:
                QMessageBox.critical(self, "Falta Qt WebEngine",
                                     "Instala el navegador integrado de Qt:\n\n  sudo pacman -S qt6-webengine")
                return None
        return self._profile

    def _fb_source(self):
        if self._fb is None:
            profile = self._web_profile()
            if profile is None:
                return None
            self._fb = facebook_web.source_class()(profile, self)
            self._fb.finished.connect(self._fb_finished)
        return self._fb

    def _fb_finished(self, result: dict) -> None:
        key = facebook_web.KEY
        ws = self._web_state()
        if not result.get("ok"):
            self._errors[key] = f"Facebook: {result.get('error', 'error desconocido')}"
            self.toast.show_message(self._errors[key], "error")
        elif not result.get("logged_in"):
            ws["logged_in"] = False
            self._errors[key] = "Tu sesión de Facebook ha caducado. Vuelve a iniciar sesión."
            self.toast.show_message("Facebook: " + self._errors[key], "error")
        else:
            self._errors.pop(key, None)
            items = facebook_web.parse_items(result.get("items") or [])
            first = not ws.get("synced")
            self.notifs[key] = merge_notifications(self.notifs.get(key, []), items)
            if first:
                cutoff = datetime.now().astimezone() - OLD_AS_READ
                self.seen.update(x.id for x in self.notifs[key] if x.timestamp < cutoff)
                if items:
                    self.toast.show_message(
                        f"Facebook (perfil y grupos): {len(items)} notificaciones importadas", "ok")
                else:
                    self.toast.show_message(
                        "Facebook: no se encontraron notificaciones en la página. Si tienes, avísame.",
                        "error")
            ws["synced"] = bool(items) or ws.get("synced", False)
        self._refresh_finished(key)

    def open_fb_login(self) -> None:
        profile = self._web_profile()
        if profile is None:
            return
        from .web_login import FacebookLoginDialog

        dlg = FacebookLoginDialog(self, profile)
        dlg.logged_in.connect(self._fb_logged_in)
        dlg.open()

    def _fb_logged_in(self) -> None:
        ws = self._web_state()
        ws["logged_in"] = True
        self._errors.pop(facebook_web.KEY, None)
        self._save()
        self._render()
        self.toast.show_message("Sesión de Facebook iniciada. Leyendo tus notificaciones…", "ok")
        self.refresh_all()

    def _logout_fb_web(self) -> None:
        if not self._confirm_disconnect("tu Facebook personal"):
            return
        profile = self._web_profile()
        if profile is not None:
            profile.cookieStore().deleteAllCookies()
            profile.clearHttpCache()
        self.state.data.setdefault("web", {})["facebook"] = {}
        self._forget(facebook_web.KEY)
        self._render()

    def closeEvent(self, event) -> None:
        for ev in self._cancels.values():
            ev.set()
        if self._fb is not None:
            self._fb.shutdown()
        self._save()
        super().closeEvent(event)


def merge_notifications(old: list[Notification], new: list[Notification]) -> list[Notification]:
    """Suma las nuevas al historial sin duplicar.

    Las conversaciones (`fb:msg:`/`ig:msg:<conv>:<fecha>`) se quedan solo con su
    último mensaje, para no listar la misma conversación varias veces.
    """
    def conv_key(x: Notification) -> str | None:
        return ":".join(x.id.split(":")[:3]) if x.id.startswith(("fb:msg:", "ig:msg:")) else None

    fresh_convs = {conv_key(x) for x in new if conv_key(x)}
    merged = {x.id: x for x in old if conv_key(x) not in fresh_convs}
    for x in new:
        prev = merged.get(x.id)
        if prev is not None and x.id.startswith("fbw:"):
            # Facebook solo da horas relativas («3 sem»): se conserva la primera estimación.
            x = replace(x, timestamp=prev.timestamp)
        merged[x.id] = x
    items = sorted(merged.values(), key=lambda x: x.timestamp, reverse=True)
    return items[:MAX_PER_NETWORK]


def store_backend(store: SecretStore) -> str:
    return store.backend_name or "no disponible"
