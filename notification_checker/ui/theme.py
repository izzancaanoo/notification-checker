"""Paletas (oscura y clara), datos visuales de cada red y hoja de estilos Qt."""

from __future__ import annotations

DARK = {
    "bg": "#0d0f14",
    "surface": "#151821",
    "surface2": "#1c202b",
    "border": "#252a37",
    "border_hover": "#363c4f",
    "text": "#eceef4",
    "text_soft": "#b9bfcc",
    "muted": "#8a90a2",
    "subtle": "#5d6375",
    "accent": "#8b5cf6",
    "accent2": "#ec4899",
    "success": "#34d399",
    "danger": "#f87171",
    "warning": "#fbbf24",
    "link": "#a78bfa",
    "link_hover": "#c4b5fd",
    "pink_soft": "#f9a8d4",
}

LIGHT = {
    "bg": "#f4f5f9",
    "surface": "#ffffff",
    "surface2": "#eef0f6",
    "border": "#e0e3ec",
    "border_hover": "#c9cedb",
    "text": "#161922",
    "text_soft": "#3b4152",
    "muted": "#666d80",
    "subtle": "#959bad",
    "accent": "#7c3aed",
    "accent2": "#db2777",
    "success": "#059669",
    "danger": "#dc2626",
    "warning": "#b45309",
    "link": "#7c3aed",
    "link_hover": "#5b21b6",
    "pink_soft": "#be185d",
}

# Paleta activa. Se modifica en el sitio para que quien haya importado `C` vea el cambio.
C = dict(DARK)

# Opciones que puede elegir el usuario.
MODES = (("system", "Sistema"), ("light", "Claro"), ("dark", "Oscuro"))
_mode = "system"


def system_prefers_dark() -> bool:
    """Tema del escritorio (Qt 6.5+). Si no se sabe, oscuro, que es el de siempre."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    try:
        return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light
    except AttributeError:
        return True


def current_mode() -> str:
    return _mode


def palette():
    from PySide6.QtGui import QColor, QPalette
    pal = QPalette()
    roles = {
        QPalette.Window: "bg", QPalette.WindowText: "text", QPalette.Base: "surface",
        QPalette.AlternateBase: "surface2", QPalette.Text: "text", QPalette.Button: "surface2",
        QPalette.ButtonText: "text", QPalette.ToolTipBase: "surface2", QPalette.ToolTipText: "text",
        QPalette.PlaceholderText: "subtle", QPalette.Highlight: "accent", QPalette.Link: "link",
        QPalette.LinkVisited: "link",
    }
    for role, key in roles.items():
        pal.setColor(role, QColor(C[key]))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    return pal


def apply_theme(mode: str) -> None:
    """Activa «system», «light» o «dark» en toda la aplicación."""
    global _mode
    from PySide6.QtWidgets import QApplication
    _mode = mode if mode in dict(MODES) else "system"
    dark = system_prefers_dark() if _mode == "system" else _mode == "dark"
    C.clear()
    C.update(DARK if dark else LIGHT)
    app = QApplication.instance()
    if app is not None:
        app.setPalette(palette())
        app.setStyleSheet(stylesheet())

NETWORKS = {
    "instagram": {"name": "Instagram", "short": "IG", "grad": ("#feda75", "#fa7e1e", "#d62976", "#962fbf")},
    "facebook": {"name": "Facebook", "short": "f", "grad": ("#2d88ff", "#1565d8")},
    "tiktok": {"name": "TikTok", "short": "TT", "grad": ("#25f4ee", "#121212", "#fe2c55")},
}

KIND_LABELS = {
    "comment": "Comentario",
    "message": "Mensaje",
    "mention": "Mención",
    "follower": "Seguidores",
    "like": "Me gusta",
    "own_comment": "Tu comentario",
    "reply": "Respuesta",
    "friend": "Amistad",
    "group": "Grupo",
    "activity": "Actividad",
    "own_message": "Tu mensaje",
    "share": "Compartido",
    "event": "Evento",
}

# Color e icono del distintivo de cada tipo de notificación.
KIND_STYLE = {
    "comment": ("#22c55e", "comment"),
    "reply": ("#14b8a6", "reply"),
    "mention": ("#3b82f6", "at"),
    "like": ("#ec4899", "heart"),
    "message": ("#8b5cf6", "mail"),
    "follower": ("#f59e0b", "userplus"),
    "friend": ("#f59e0b", "userplus"),
    "group": ("#06b6d4", "accounts"),
    "activity": ("#64748b", "bell"),
    "own_comment": ("#64748b", "comment"),
    "own_message": ("#64748b", "mail"),
    "share": ("#f97316", "share"),
    "event": ("#eab308", "calendar"),
}

FONT_FAMILIES = ["Inter", "Cantarell", "Noto Sans", "Segoe UI", "DejaVu Sans", "sans-serif"]


def stylesheet() -> str:
    c = C
    return f"""
* {{ outline: none; }}
QWidget {{ color: {c['text']}; font-size: 14px; }}
QMainWindow, #root {{ background: {c['bg']}; }}
#scrollContent, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

#sidebar {{ background: {c['surface']}; border-right: 1px solid {c['border']}; }}
#brandTitle {{ font-size: 15px; font-weight: 700; }}
#brandSub {{ font-size: 11px; color: {c['muted']}; }}
#navButton {{
    text-align: left; padding: 11px 14px; border-radius: 11px; border: none;
    background: transparent; color: {c['muted']}; font-weight: 600;
}}
#navButton:hover {{ background: {c['surface2']}; color: {c['text']}; }}
#navButton:checked {{
    color: {c['text']};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(139, 92, 246, 0.28), stop:1 rgba(236, 72, 153, 0.10));
}}
#navBadge {{
    background: {c['accent2']}; color: white; border-radius: 9px;
    padding: 1px 7px; font-size: 11px; font-weight: 700;
}}
#sideFooter {{ color: {c['subtle']}; font-size: 11px; }}

#pageTitle {{ font-size: 24px; font-weight: 800; }}
#pageSubtitle {{ color: {c['muted']}; font-size: 13px; }}
#hero {{ font-size: 30px; font-weight: 800; }}
#sectionTitle {{ font-size: 16px; font-weight: 700; }}
#muted {{ color: {c['muted']}; }}
#small {{ color: {c['muted']}; font-size: 12px; }}
#catTitle {{ font-size: 15px; font-weight: 700; }}
#catCount {{ color: {c['muted']}; font-size: 12px; font-weight: 600; }}
#catUnread {{
    background: rgba(236, 72, 153, 0.16); color: {c['pink_soft']}; border-radius: 9px;
    padding: 1px 8px; font-size: 11px; font-weight: 700;
}}
#catTile {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 14px; }}
#catTile:hover {{ background: {c['surface2']}; border-color: {c['border_hover']}; }}
#catTileValue {{ font-size: 20px; font-weight: 800; }}
#catTileName {{ color: {c['text_soft']}; font-size: 12px; font-weight: 600; }}
#catTileSub {{ color: {c['muted']}; font-size: 11px; }}
#dayHeader {{ color: {c['subtle']}; font-size: 12px; font-weight: 700; letter-spacing: 1px; }}
#error {{ color: {c['danger']}; font-size: 12px; }}
#ok {{ color: {c['success']}; font-size: 12px; font-weight: 600; }}

#pill {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 14px; }}
#pill:hover {{ border-color: {c['border_hover']}; }}
#pillValue {{ font-size: 17px; font-weight: 800; }}
#pillCaption {{ font-size: 11px; color: {c['muted']}; }}

#card {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 18px; }}
#notifCard {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 14px; }}
#notifCard[unread="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(139, 92, 246, 0.10), stop:1 rgba(139, 92, 246, 0.03));
    border-color: rgba(139, 92, 246, 0.30);
}}
#notifCard:hover {{ background: {c['surface2']}; border-color: {c['border_hover']}; }}
#notifTitle {{ font-size: 14px; font-weight: 700; }}
#notifWho {{ font-size: 13px; }}
#notifBody {{ color: {c['muted']}; }}
#statValue {{ font-size: 19px; font-weight: 800; }}
#statLabel {{ color: {c['muted']}; font-size: 11px; }}
#cardName {{ font-size: 16px; font-weight: 700; }}

QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accent']}, stop:1 {c['accent2']});
    color: white; border: none; border-radius: 11px; padding: 10px 18px; font-weight: 700;
}}
QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #9b72ff, stop:1 #f45fa8);
}}
QPushButton#primary:disabled {{ background: {c['surface2']}; color: {c['subtle']}; }}
QPushButton#ghost {{
    background: {c['surface2']}; border: 1px solid {c['border']}; border-radius: 11px;
    padding: 9px 15px; font-weight: 600;
}}
QPushButton#ghost:hover {{ border-color: {c['accent']}; }}
QPushButton#ghost:disabled {{ color: {c['subtle']}; }}
QPushButton#link {{ background: transparent; border: none; color: {c['link']}; font-weight: 600; padding: 4px; }}
QPushButton#link:hover {{ color: {c['link_hover']}; }}
QPushButton#chip {{
    background: transparent; border: 1px solid {c['border']}; border-radius: 16px;
    padding: 7px 15px; color: {c['muted']}; font-weight: 600;
}}
QPushButton#chip:hover {{ color: {c['text']}; border-color: {c['border_hover']}; }}
QPushButton#chip:checked {{ background: {c['text']}; color: {c['bg']}; border-color: {c['text']}; }}
QPushButton#iconButton {{
    background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 14px;
}}
QPushButton#iconButton:hover {{ border-color: {c['accent']}; }}

QLineEdit {{
    background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 10px;
    padding: 9px 12px; selection-background-color: {c['accent']};
}}
QLineEdit:focus {{ border-color: {c['accent']}; }}
QLineEdit[readOnly="true"] {{ color: {c['muted']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 3px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {c['border_hover']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QToolTip {{
    background: {c['surface2']}; color: {c['text']}; border: 1px solid {c['border']};
    padding: 7px 9px; border-radius: 8px;
}}
#toast {{
    background: {c['surface2']}; border: 1px solid {c['border_hover']}; border-radius: 12px;
    padding: 12px 18px; font-weight: 600;
}}
QDialog#wizard {{ background: {c['bg']}; }}
QTextBrowser#updateNotes {{
    background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px;
    padding: 10px 14px; color: {c['text_soft']};
}}
QProgressBar#updateBar {{ background: {c['surface2']}; border: none; border-radius: 4px; }}
QProgressBar#updateBar::chunk {{
    border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accent']}, stop:1 {c['accent2']});
}}
#versionLink {{ background: transparent; border: none; color: {c['subtle']}; font-size: 11px;
    text-align: left; padding: 2px 0; }}
#versionLink:hover {{ color: {c['link']}; }}
#themeSwitch {{ background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QPushButton#themeOption {{
    background: transparent; border: none; border-radius: 7px; padding: 5px 0;
    color: {c['muted']}; font-size: 12px; font-weight: 600;
}}
QPushButton#themeOption:hover {{ color: {c['text']}; }}
QPushButton#themeOption:checked {{ background: {c['surface2']}; color: {c['text']}; }}
#wizardRail {{ background: {c['surface']}; border-right: 1px solid {c['border']}; }}
#wizardTitle {{ font-size: 22px; font-weight: 800; }}
#railItem {{ color: {c['subtle']}; padding: 8px 10px; font-weight: 600; }}
#railDone {{ color: {c['success']}; padding: 8px 10px; font-weight: 600; }}
#railCurrent {{
    color: {c['text']}; padding: 8px 10px; font-weight: 700; border-radius: 9px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(139, 92, 246, 0.28), stop:1 rgba(236, 72, 153, 0.10));
}}
#stepNum {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c['accent']}, stop:1 {c['accent2']});
    color: white; border-radius: 12px; font-size: 12px; font-weight: 800;
}}
QCheckBox {{ spacing: 10px; font-weight: 600; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 6px; border: 1px solid {c['border_hover']};
    background: {c['bg']};
}}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; }}
QMessageBox, QInputDialog {{ background: {c['surface']}; }}
QComboBox {{ background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 10px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; selection-background-color: {c['accent']}; }}
"""
