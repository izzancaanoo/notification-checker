"""Notificaciones de tu perfil personal de Facebook (incluidos los grupos).

La API de Meta no da acceso a ellas: perfiles personales cerrados desde 2018 y API de
Grupos retirada en 2024. Por eso se leen de facebook.com/notifications dentro de un
navegador integrado, con TU sesión, guardada solo en este equipo.

* `parse_items()` convierte lo extraído de la página en `Notification` (sin Qt, testeable).
* `FacebookWebSource` carga la página en una vista que no se muestra en pantalla, baja
  para cargar más y extrae los elementos con JavaScript.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

from .models import Notification, now_utc

log = logging.getLogger(__name__)

NOTIF_URL = "https://www.facebook.com/notifications"
LOGIN_URL = "https://www.facebook.com/login/?next=https%3A%2F%2Fwww.facebook.com%2Fnotifications"
KEY = "facebook_web"  # clave de esta fuente en el estado y en la lista de notificaciones

# ------------------------------------------------------------------ análisis
_REL_UNITS = (
    (r"(?:min|mins|minutos?|m)", "minutes"),
    (r"(?:h|hr|hrs|horas?)", "hours"),
    (r"(?:d|días?|dias?)", "days"),
    (r"(?:sem|semanas?|w|wk|wks)", "weeks"),
    (r"(?:a|años?|anos?|y|yr|yrs)", "years"),
)
_REL_RE = [(re.compile(rf"^(?:hace\s+)?(\d+)\s*{u}\.?(?:\s+ago)?$", re.I), unit) for u, unit in _REL_UNITS]
_NOW_RE = re.compile(r"^(ahora|ahora mismo|hace un momento|just now|now|un momento)$", re.I)
_NOISE = re.compile(
    r"^(no leída|no leida|unread|nueva|new|marcar como leída|mark as read|·|ver más|see more|"
    r"\d+ reacciones?|\d+ reactions?)$", re.I)
_VERB = re.compile(
    r"\s+(?=(?:ha|han|te|le|les|has|también|tambien|reaccionó|reaccionaron|comentó|comentaron|"
    r"respondió|respondieron|publicó|publicaron|compartió|compartieron|mencionó|aceptó|invitó|"
    r"agregó|añadió|cumple|commented|replied|mentioned|reacted|liked|shared|posted|invited|"
    r"added|accepted|also|is|are|was|were|tagged)\b)", re.I)


def parse_relative(text: str, now: datetime) -> datetime | None:
    text = " ".join(text.split()).strip().lower()
    if _NOW_RE.match(text):
        return now
    for rx, unit in _REL_RE:
        m = rx.match(text)
        if m:
            n = int(m.group(1))
            if unit == "years":
                return now - timedelta(days=365 * n)
            return now - timedelta(**{unit: n})
    return None


def _kind(ntype: str, sentence: str) -> str:
    t, s = ntype.lower(), sentence.lower()
    if "mention" in t or "tag" in t or "mencion" in s or "mentioned" in s or "etiquet" in s \
            or "tagged" in s:
        return "mention"
    # Antes que los comentarios: «reaccionó a tu comentario» es una reacción.
    if "reaction" in t or "like" in t or "reaccion" in s or "le gusta" in s or "les gusta" in s \
            or "liked" in s or "reacted" in s:
        return "like"
    if "reply" in t or "respondi" in s or "replied" in s:
        return "reply"
    if "comment" in t or "coment" in s or "commented" in s:
        return "comment"
    if "share" in t or "compartió" in s or "compartieron" in s or "shared" in s:
        return "share"
    if "event" in t or "birthday" in t or "evento" in s or "event" in s or "cumple" in s \
            or "birthday" in s:
        return "event"
    if "friend" in t or "follow" in t or "amistad" in s or "friend" in s or "seguir" in s \
            or "follow" in s:
        return "friend"
    if "group" in t or "grupo" in s or "group" in s:
        return "group"
    return "activity"


def _split_actor(sentence: str) -> str:
    m = _VERB.search(sentence)
    if not m or m.start() == 0 or m.start() > 120:
        return ""
    return sentence[:m.start()].strip()


def _highlight(sentence: str) -> str:
    """El grupo o la página al final de la frase («… en Cuidadores de demencia»).

    Se toma la primera aparición de « en » seguida de mayúscula, para que nombres como
    «Huerto urbano en casa» queden completos.
    """
    for sep in (" en el grupo ", " en ", " in "):
        idx = sentence.find(sep)
        while idx > 0:
            tail = sentence[idx + len(sep):].strip().rstrip(".:")
            if 2 <= len(tail) <= 90 and tail[:1].isupper():
                return tail
            idx = sentence.find(sep, idx + 1)
    return ""


def parse_items(raw_items: list[dict], now: datetime | None = None) -> list[Notification]:
    now = now or now_utc()
    out: list[Notification] = []
    seen: set[str] = set()
    for item in raw_items:
        lines = [" ".join(str(x).split()) for x in item.get("lines") or []]
        lines = [x for x in lines if x and not _NOISE.match(x)]
        when = None
        rest = []
        for line in lines:
            ts = parse_relative(line, now)
            if ts is not None and when is None:
                when = ts
            elif ts is None:
                rest.append(line)
        sentence = " ".join(rest).strip()
        if not sentence:
            continue
        href = item.get("href") or ""
        query = parse_qs(urlparse(href).query)
        nid = (query.get("notif_id") or [""])[0] or item.get("id") or \
            hashlib.sha1((href + sentence).encode()).hexdigest()[:16]
        nid = f"fbw:{nid}"
        if nid in seen:
            continue
        seen.add(nid)
        ntype = (query.get("notif_t") or [""])[0] or item.get("type", "")
        image = item.get("img") or ""
        out.append(Notification(
            id=nid,
            network="facebook",
            kind=_kind(ntype, sentence),
            title=sentence[:220] + ("…" if len(sentence) > 220 else ""),
            body="",
            timestamp=when or now,
            url=href if href.startswith("https://") else "",
            actor=_split_actor(sentence),
            image_url=image if image.startswith("https://") else "",
            highlight=_highlight(sentence),
        ))
    return out


# ------------------------------------------------------------- JavaScript
_SCROLL_JS = r"""
(() => {
  const rx = /^(ver notificaciones anteriores|see previous notifications|ver más|see more)$/i;
  for (const b of document.querySelectorAll('div[role="button"], a[role="button"], span[role="button"]')) {
    if (rx.test((b.innerText || '').trim())) { b.click(); break; }
  }
  const a = document.querySelectorAll('a[href*="notif_id="]');
  if (a.length) a[a.length - 1].scrollIntoView({block: 'end'});
  else window.scrollTo(0, document.body.scrollHeight);
  return a.length;
})()
"""

_EXTRACT_JS = r"""
(() => {
  const loc = location.href;
  const login = !!document.querySelector('input[name="email"], input[name="pass"], form[action*="login"]')
                || /\/login|\/checkpoint|\/recover/.test(location.pathname);
  const timeRx = /^(hace\s+)?\d+\s*(min|m|h|d|sem|w|a|y)\b|^(ahora|just now)/i;
  let anchors = [...document.querySelectorAll('a[href*="notif_id="]')];
  if (!anchors.length) {
    // Plan B: enlaces del área principal cuya última línea es una hora relativa.
    anchors = [...document.querySelectorAll('[role="main"] a[href]')].filter(a => {
      const l = (a.innerText || '').split('\n').map(s => s.trim()).filter(Boolean);
      return l.length >= 2 && timeRx.test(l[l.length - 1]);
    });
  }
  const items = anchors.map(a => {
    const im = a.querySelector('image');
    const img = im ? (im.getAttribute('xlink:href') || im.getAttribute('href') || '')
                   : ((a.querySelector('img') || {}).src || '');
    return {href: a.href, lines: (a.innerText || '').split('\n'), img: img};
  });
  return JSON.stringify({login: login, url: loc, items: items});
})()
"""


# ------------------------------------------------------------------- fuente
def _create_source_class():
    """Se crea bajo demanda para no importar QtWebEngine si no se usa."""
    from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView

    class FacebookWebSource(QObject):
        """Carga facebook.com/notifications en una vista que no se muestra en pantalla."""

        finished = Signal(object)  # dict(ok, logged_in, items, error)

        def __init__(self, profile, parent=None) -> None:
            super().__init__(parent)
            self.view = QWebEngineView()
            self.page = QWebEnginePage(profile, self.view)
            self.view.setPage(self.page)
            # Necesita un tamaño real para que Facebook cargue la lista al bajar.
            self.view.setAttribute(Qt.WA_DontShowOnScreen, True)
            self.view.resize(1100, 1600)
            self.view.show()
            self.page.loadFinished.connect(self._loaded)
            self._busy = False
            self._waiting_load = False
            self._scrolls = 0
            self._timeout = QTimer(self, singleShot=True, interval=90_000)
            self._timeout.timeout.connect(lambda: self._done({"ok": False, "error": "Tiempo de espera agotado"}))

        @property
        def busy(self) -> bool:
            return self._busy

        def refresh(self, deep: bool = False) -> None:
            if self._busy:
                return
            self._busy = True
            self._waiting_load = True
            self._scrolls = 8 if deep else 2
            self._timeout.start()
            self.page.load(QUrl(NOTIF_URL))

        def _loaded(self, ok: bool) -> None:
            if not self._waiting_load:
                return
            self._waiting_load = False
            if not ok:
                self._done({"ok": False, "error": "No se pudo cargar Facebook"})
                return
            # Se espera a que la página pinte las notificaciones (antes, 3,5 s fijos).
            self._ready_polls = 12  # 12 × 0,3 s ≈ 3,5 s como máximo
            self._wait_ready()

        def _wait_ready(self) -> None:
            if not self._busy:
                return
            self.page.runJavaScript(_EXTRACT_JS, 0, self._ready_checked)

        def _ready_checked(self, result) -> None:
            if not self._busy:
                return
            try:
                data = json.loads(result or "{}")
            except (TypeError, ValueError):
                data = {}
            self._ready_polls -= 1
            if data.get("items") or data.get("login") or self._ready_polls <= 0:
                self._scroll()
            else:
                QTimer.singleShot(300, self._wait_ready)

        def _scroll(self) -> None:
            if not self._busy:
                return
            if self._scrolls > 0:
                self._scrolls -= 1
                self.page.runJavaScript(_SCROLL_JS, 0, lambda _r: QTimer.singleShot(1800, self._scroll))
            else:
                self.page.runJavaScript(_EXTRACT_JS, 0, self._extracted)

        def _extracted(self, result) -> None:
            try:
                data = json.loads(result or "{}")
            except (TypeError, ValueError):
                data = {}
            if data.get("login"):
                self._done({"ok": True, "logged_in": False, "items": []})
                return
            raw = data.get("items") or []
            log.info("Facebook web: %d elementos encontrados", len(raw))
            self._done({"ok": True, "logged_in": True, "items": raw})

        def _done(self, result: dict) -> None:
            if not self._busy:
                return
            self._busy = False
            self._timeout.stop()
            self.page.load(QUrl("about:blank"))  # libera memoria
            self.finished.emit(result)

        def shutdown(self) -> None:
            self._timeout.stop()
            self.view.close()
            self.view.deleteLater()

    return FacebookWebSource


def make_profile(storage_dir, parent):
    """Perfil de navegador persistente (cookies de Facebook) en una carpeta privada."""
    from PySide6.QtWebEngineCore import QWebEngineProfile

    from .storage import ensure_private_dir

    ensure_private_dir(storage_dir)
    profile = QWebEngineProfile("notification-checker", parent)
    profile.setPersistentStoragePath(str(storage_dir / "storage"))
    profile.setCachePath(str(storage_dir / "cache"))
    profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
    # Quita la marca «QtWebEngine/x» para que Facebook la trate como Chromium normal.
    ua = re.sub(r"\s*QtWebEngine/\S+", "", profile.httpUserAgent())
    profile.setHttpUserAgent(ua)
    return profile


def source_class():
    return _create_source_class()
