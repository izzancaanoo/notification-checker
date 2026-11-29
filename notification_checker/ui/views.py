"""Vistas principales: Inicio, Notificaciones y Cuentas."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from ..models import NETWORKS as NETWORK_IDS
from ..models import DailyStat, Notification, Profile
from . import icons
from .categories import BY_KEY, CATEGORIES, group_by_category
from .format import day_group, fmt_num, greeting_for_hour
from .theme import C, NETWORKS
from .widgets import (
    Avatar, CategoryHeader, CategoryTile, FlowLayout, MiniStat, NetworkBadge, NotificationCard, label,
)


def scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("scrollContent")
    lay = QVBoxLayout(content)
    lay.setContentsMargins(0, 0, 12, 24)
    lay.setSpacing(16)
    area.setWidget(content)
    area.viewport().setAutoFillBackground(False)
    return area, lay


def clear_layout(lay) -> None:
    while lay.count():
        item = lay.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def button(text: str, name: str = "ghost") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    return b


# ===================================================================== Inicio
class AccountCard(QFrame):
    connect_requested = Signal()

    def __init__(self, network: str) -> None:
        super().__init__()
        self.network = network
        self.setObjectName("card")
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(12)
        self.avatar = Avatar(network, 56)
        top.addWidget(self.avatar)
        names = QVBoxLayout()
        names.setSpacing(2)
        self.name = label(NETWORKS[network]["name"], "cardName")
        self.handle = label("Sin conectar", "small")
        names.addWidget(self.name)
        names.addWidget(self.handle)
        top.addLayout(names, 1)
        top.addWidget(NetworkBadge(network, 24), 0, Qt.AlignTop)
        lay.addLayout(top)

        self.stats_row = QWidget()
        row = QHBoxLayout(self.stats_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.followers = MiniStat("Seguidores")
        self.posts = MiniStat("Publicaciones" if network != "tiktok" else "Vídeos")
        self.daily = MiniStat("Visitas 24 h")
        for w in (self.followers, self.posts, self.daily):
            row.addWidget(w)
        lay.addWidget(self.stats_row)

        self.connect_btn = button("Conectar cuenta", "primary")
        self.connect_btn.clicked.connect(self.connect_requested)
        lay.addWidget(self.connect_btn)
        lay.addStretch(1)

    def update_data(self, connected: bool, profile: Profile | None, stat: DailyStat | None,
                    avatar: bytes | None) -> None:
        self.connect_btn.setVisible(not connected)
        self.stats_row.setVisible(connected)
        if not connected:
            self.name.setText(NETWORKS[self.network]["name"])
            self.handle.setText("Sin conectar")
            self.avatar.set_text(NETWORKS[self.network]["name"])
            self.avatar.set_image(None)
            return
        if profile:
            self.name.setText(profile.display_name or NETWORKS[self.network]["name"])
            self.handle.setText(f"@{profile.username}" if profile.username else NETWORKS[self.network]["name"])
            self.avatar.set_text(profile.display_name)
            self.followers.set_value(fmt_num(profile.followers))
            self.posts.set_value(fmt_num(profile.posts))
            self.posts.setVisible(profile.posts is not None)
        else:
            self.handle.setText("Cargando…")
        self.avatar.set_image(avatar)
        if stat and stat.value is not None:
            self.daily.set_value(("≈ " if stat.approximate else "") + fmt_num(stat.value))
            self.daily.setToolTip(f"{stat.label}\n{stat.note}".strip())
        else:
            self.daily.set_value("—")
            self.daily.setToolTip(stat.note if stat else "")


class DashboardView(QWidget):
    go_accounts = Signal()
    go_notifications = Signal()
    open_category = Signal(str)
    open_notification = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        area, lay = scroll_page()
        outer.addWidget(area)

        self.hero = label("", "hero")
        self.sub = label("Este es el resumen de tus redes.", "muted")
        lay.addWidget(self.hero)
        lay.addWidget(self.sub)
        lay.addSpacing(6)

        cards = QHBoxLayout()
        cards.setSpacing(16)
        self.cards: dict[str, AccountCard] = {}
        for n in NETWORK_IDS:
            card = AccountCard(n)
            card.connect_requested.connect(self.go_accounts)
            self.cards[n] = card
            cards.addWidget(card)
        lay.addLayout(cards)
        lay.addSpacing(10)

        self.cat_title = label("Por categoría", "sectionTitle")
        lay.addWidget(self.cat_title)
        self.cat_box = QWidget()
        self.cat_flow = FlowLayout(self.cat_box, spacing=10)
        lay.addWidget(self.cat_box)
        lay.addSpacing(10)

        head = QHBoxLayout()
        head.addWidget(label("Notificaciones recientes", "sectionTitle"))
        head.addStretch(1)
        more = button("Ver todas →", "link")
        more.clicked.connect(self.go_notifications)
        head.addWidget(more)
        lay.addLayout(head)

        self.recent = QVBoxLayout()
        self.recent.setSpacing(10)
        lay.addLayout(self.recent)
        lay.addStretch(1)

    def update_data(self, name: str, connected: dict, profiles: dict, stats: dict,
                    avatars: dict, notifications: list[Notification], seen: set) -> None:
        greet = greeting_for_hour()
        self.hero.setText(f"{greet}, {name} 👋" if name else f"{greet} 👋")
        any_connected = any(connected.values())
        self.sub.setText(
            "Este es el resumen de tus redes." if any_connected
            else "Conecta tus cuentas en «Cuentas» para empezar."
        )
        for n, card in self.cards.items():
            card.update_data(connected.get(n, False), profiles.get(n), stats.get(n), avatars.get(n))

        clear_layout(self.cat_flow)
        groups = group_by_category(notifications)
        for cat in CATEGORIES:
            items = groups[cat.key]
            if not items:
                continue
            tile = CategoryTile(cat, len(items), sum(1 for x in items if x.id not in seen))
            tile.clicked.connect(self.open_category)
            self.cat_flow.addWidget(tile)
        self.cat_title.setVisible(bool(notifications))
        self.cat_box.setVisible(bool(notifications))
        self.cat_flow.invalidate()
        self.cat_box.updateGeometry()

        clear_layout(self.recent)
        self._cards = {}
        if not notifications:
            empty = label("Aún no hay notificaciones." if any_connected else
                          "Cuando conectes una cuenta verás aquí su actividad.", "muted")
            empty.setAlignment(Qt.AlignCenter)
            empty.setMinimumHeight(90)
            self.recent.addWidget(empty)
            return
        for n in notifications[:5]:
            card = NotificationCard(n, n.id in seen)
            card.clicked.connect(self.open_notification)
            self._cards[n.id] = card
            self.recent.addWidget(card)

    def mark_read(self, notification_id: str) -> None:
        card = getattr(self, "_cards", {}).get(notification_id)
        if card:
            card.set_read(True)


# ============================================================== Notificaciones
PAGE_SIZE = 100
PREVIEW_PER_CATEGORY = 3


class NotificationsView(QWidget):
    """Notificaciones clasificadas por categoría.

    En «Todas» se ve una sección por categoría con sus últimas notificaciones; al elegir
    una categoría se listan todas las suyas agrupadas por día.
    """

    open_notification = Signal(object)
    mark_all_read = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._items: list[Notification] = []
        self._seen: set = set()
        self._filter = "all"
        self._category = "all"
        self._unread_only = False
        self._limit = PAGE_SIZE
        self._cards: dict[str, NotificationCard] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for key, text in (("all", "Todas las redes"), *((n, NETWORKS[n]["name"]) for n in NETWORK_IDS),
                          ("fbweb", "Perfil y grupos")):
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setChecked(key == "all")
            chip.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self.group.addButton(chip)
            bar.addWidget(chip)
        bar.addSpacing(8)
        self.unread_chip = button("Solo sin leer", "chip")
        self.unread_chip.setCheckable(True)
        self.unread_chip.toggled.connect(self._set_unread)
        bar.addWidget(self.unread_chip)
        bar.addStretch(1)
        mark = button("Marcar todo como leído")
        self.mark_btn = mark
        mark.setIcon(icons.icon("check", C["text"]))
        mark.clicked.connect(self.mark_all_read)
        bar.addWidget(mark)
        lay.addLayout(bar)

        # Chips de categoría (se rehacen con cada cambio para mostrar los recuentos).
        self.cat_box = QWidget()
        self.cat_flow = FlowLayout(self.cat_box, spacing=8)
        self.cat_group = QButtonGroup(self)
        self.cat_group.setExclusive(True)
        lay.addWidget(self.cat_box)

        area, self.list = scroll_page()
        self.area = area
        self.list.setSpacing(10)
        lay.addWidget(area, 1)

    def retheme(self) -> None:
        self.mark_btn.setIcon(icons.icon("check", C["text"]))

    # ------------------------------------------------------------- filtros
    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._limit = PAGE_SIZE
        self._rebuild()

    def _set_unread(self, on: bool) -> None:
        self._unread_only = on
        self._limit = PAGE_SIZE
        self._rebuild()

    def set_category(self, key: str) -> None:
        self._category = key if key in BY_KEY else "all"
        self._limit = PAGE_SIZE
        self._rebuild()
        self.area.verticalScrollBar().setValue(0)

    def _show_more(self) -> None:
        self._limit += PAGE_SIZE
        self._rebuild()

    def mark_read(self, notification_id: str) -> None:
        card = self._cards.get(notification_id)
        if card:
            card.set_read(True)

    def set_data(self, notifications: list[Notification], seen: set) -> None:
        self._items = notifications
        self._seen = seen
        self._rebuild()

    def _matches_network(self, n: Notification) -> bool:
        return (self._filter == "all" or n.network == self._filter
                or (self._filter == "fbweb" and n.id.startswith("fbw:")))

    # ------------------------------------------------------------ montaje
    def _rebuild_categories(self, groups: dict[str, list[Notification]]) -> None:
        for b in self.cat_group.buttons():
            self.cat_group.removeButton(b)
        clear_layout(self.cat_flow)
        total = sum(len(v) for v in groups.values())
        entries = [("all", "Todas", total, "")]
        entries += [(c.key, c.short, len(groups[c.key]), c.hint) for c in CATEGORIES
                    if groups[c.key] or c.key == self._category]
        for key, text, count, hint in entries:
            chip = button(f"{text}  {fmt_num(count)}", "chip")
            chip.setCheckable(True)
            chip.setChecked(key == self._category)
            chip.setToolTip(hint)
            chip.clicked.connect(lambda _=False, k=key: self.set_category(k))
            self.cat_group.addButton(chip)
            self.cat_flow.addWidget(chip)

    def _empty(self, text: str) -> None:
        empty = label(text, "muted")
        empty.setAlignment(Qt.AlignCenter)
        empty.setMinimumHeight(220)
        self.list.addWidget(empty)
        self.list.addStretch(1)

    def _add_card(self, n: Notification) -> None:
        card = NotificationCard(n, n.id in self._seen)
        card.clicked.connect(self.open_notification)
        self._cards[n.id] = card
        self.list.addWidget(card)

    def _rebuild(self) -> None:
        clear_layout(self.list)
        self._cards = {}
        items = [n for n in self._items if self._matches_network(n)
                 and (not self._unread_only or n.id not in self._seen)]
        groups = group_by_category(items)
        self._rebuild_categories(groups)

        if not items:
            self._empty("Todo al día ✨" if self._items else "No hay notificaciones todavía.")
            return
        if self._category == "all":
            self._build_overview(groups)
        else:
            self._build_category(groups[self._category])

    def _build_overview(self, groups: dict[str, list[Notification]]) -> None:
        """Una sección por categoría con sus notificaciones más recientes."""
        for cat in CATEGORIES:
            items = groups[cat.key]
            if not items:
                continue
            unread = sum(1 for x in items if x.id not in self._seen)
            head = CategoryHeader(cat, len(items), unread)
            head.setContentsMargins(0, 10 if self.list.count() else 0, 0, 0)
            self.list.addWidget(head)
            for n in items[:PREVIEW_PER_CATEGORY]:
                self._add_card(n)
            if len(items) > PREVIEW_PER_CATEGORY:
                more = button(f"Ver las {fmt_num(len(items))} de «{cat.short}» →", "link")
                more.clicked.connect(lambda _=False, k=cat.key: self.set_category(k))
                self.list.addWidget(more, 0, Qt.AlignLeft)
        self.list.addStretch(1)

    def _build_category(self, items: list[Notification]) -> None:
        cat = BY_KEY[self._category]
        if not items:
            self._empty(f"No hay notificaciones en «{cat.name}».")
            return
        back = button("← Todas las categorías", "link")
        back.clicked.connect(lambda: self.set_category("all"))
        self.list.addWidget(back, 0, Qt.AlignLeft)
        self.list.addWidget(CategoryHeader(cat, len(items),
                                           sum(1 for x in items if x.id not in self._seen)))
        current = None
        for n in items[:self._limit]:
            group = day_group(n.timestamp)
            if group != current:
                current = group
                head = label(group, "dayHeader")
                head.setContentsMargins(4, 8, 0, 0)
                self.list.addWidget(head)
            self._add_card(n)
        remaining = len(items) - self._limit
        if remaining > 0:
            more = button(f"Mostrar más ({remaining} restantes)")
            more.clicked.connect(self._show_more)
            self.list.addWidget(more, 0, Qt.AlignHCenter)
        else:
            end = label(f"{len(items)} notificaciones", "small")
            end.setAlignment(Qt.AlignCenter)
            self.list.addWidget(end)
        self.list.addStretch(1)
