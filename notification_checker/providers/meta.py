"""Facebook (Páginas) e Instagram (cuentas profesionales) vía Meta Graph API.

Una única app de Meta con «Inicio de sesión con Facebook» da acceso a ambos:
la cuenta de Instagram profesional se obtiene a través de la Página vinculada.
"""

from __future__ import annotations

import logging
import secrets
import threading
import webbrowser
from datetime import timedelta
from typing import Callable
from urllib.parse import urlencode

from ..models import SYNC_VERSION, DailyStat, Notification, Profile, RefreshResult, now_utc, parse_iso
from ..net import ApiError, AuthError, InvalidCredentials, get_bytes, get_json, request_json
from ..oauth import CallbackServer
from ..storage import SecretStore

log = logging.getLogger(__name__)

GRAPH_VERSION = "v25.0"
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
DIALOG = f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth"

REDIRECT_PORT = 8765
REDIRECT_PATH = "/meta/callback/"
REDIRECT_URI = f"http://localhost:{REDIRECT_PORT}{REDIRECT_PATH}"

SCOPES = (
    "public_profile",
    "pages_show_list",
    "pages_read_engagement",
    "pages_read_user_content",
    "read_insights",
    "pages_messaging",
    "business_management",
    "instagram_basic",
    "instagram_manage_comments",
    "instagram_manage_insights",
    "instagram_manage_messages",
)

# Se prueban en orden: Meta ha retirado varias métricas de Página en 2025-2026.
FB_METRICS = (
    ("page_views_total", "Visitas a la página"),
    ("page_total_media_view_unique", "Personas que vieron tu contenido"),
    ("page_media_view", "Visualizaciones de contenido"),
)
IG_METRICS = (
    ("profile_views", "Visitas al perfil"),
    ("views", "Visualizaciones"),
    ("reach", "Cuentas alcanzadas"),
)

SECRET_KEY = "meta"


# Primera sincronización (historial completo) frente a actualizaciones normales.
FULL_MAX_POSTS = 100
RECENT_MAX_POSTS = 25
MAX_COMMENTS_PER_POST = 200
FULL_MAX_CONVERSATIONS = 100
FULL_MAX_TAGS = 100


def _get(url: str, params: dict | None = None) -> dict:
    try:
        return get_json(url, params=params)
    except ApiError as exc:
        if exc.code in (190, 102):
            raise AuthError(
                "La sesión de Meta ha caducado o se ha revocado. Vuelve a conectar la cuenta.",
                status=exc.status, code=exc.code,
            ) from None
        raise


def graph_get(path: str, token: str, **params) -> dict:
    params["access_token"] = token
    return _get(f"{GRAPH}/{path.lstrip('/')}", params)


def graph_all(path: str, token: str, max_items: int, **params) -> list[dict]:
    """Sigue la paginación (`paging.next`) hasta reunir `max_items` elementos."""
    params.setdefault("limit", min(100, max_items))
    data = graph_get(path, token, **params)
    items: list[dict] = []
    while True:
        items.extend(data.get("data") or [])
        nxt = (data.get("paging") or {}).get("next")
        if not nxt or len(items) >= max_items:
            return items[:max_items]
        data = _get(nxt)  # la URL `next` ya incluye el token


def _num(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, dict):  # métricas con desglose
        return int(sum(v for v in value.values() if isinstance(v, (int, float))))
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- auth
class MetaAuth:
    def __init__(self, store: SecretStore) -> None:
        self.store = store

    @staticmethod
    def verify_app(app_id: str, app_secret: str) -> str:
        """Comprueba App ID + App Secret pidiendo un token de app. Devuelve el nombre de la app."""
        try:
            data = get_json(f"{GRAPH}/oauth/access_token", params={
                "client_id": app_id,
                "client_secret": app_secret,
                "grant_type": "client_credentials",
            })
        except ApiError as exc:
            if exc.status in (400, 401, 403):
                raise InvalidCredentials(str(exc), status=exc.status, code=exc.code) from None
            raise
        try:
            info = graph_get(app_id, data["access_token"], fields="name")
            return info.get("name") or app_id
        except ApiError:
            return app_id

    def login(self, app_id: str, app_secret: str, config_id: str = "",
              cancel: threading.Event | None = None) -> tuple[dict, list[dict]]:
        """Flujo OAuth en el navegador. Devuelve (secreto sin página, páginas disponibles)."""
        state = secrets.token_urlsafe(24)
        params = {
            "client_id": app_id,
            "redirect_uri": REDIRECT_URI,
            "state": state,
            "response_type": "code",
            "auth_type": "rerequest",  # vuelve a pedir permisos nuevos o rechazados
        }
        if config_id:
            params["config_id"] = config_id  # Facebook Login for Business
        else:
            params["scope"] = ",".join(SCOPES)

        with CallbackServer(REDIRECT_PORT, REDIRECT_PATH) as server:
            webbrowser.open(f"{DIALOG}?{urlencode(params)}")
            result = server.wait(state, cancel)

        short = get_json(f"{GRAPH}/oauth/access_token", params={
            "client_id": app_id,
            "client_secret": app_secret,
            "redirect_uri": REDIRECT_URI,
            "code": result["code"],
        })
        token, expires_at = self._long_lived(app_id, app_secret, short["access_token"])
        secret = {
            "app_id": app_id,
            "app_secret": app_secret,
            "config_id": config_id,
            "user_token": token,
            "user_token_expires_at": expires_at,
        }
        secret["missing_scopes"] = self.missing_scopes(token)
        return secret, self.list_pages(token)

    def login_with_token(self, token: str, app_id: str = "", app_secret: str = "",
                         config_id: str = "") -> tuple[dict, list[dict]]:
        """Alternativa: token pegado desde el Explorador de la API Graph."""
        expires_at = None
        if app_id and app_secret:
            try:
                token, expires_at = self._long_lived(app_id, app_secret, token)
            except ApiError as exc:
                log.info("No se pudo convertir el token en uno de larga duración: %s", exc)
        secret = {
            "app_id": app_id,
            "app_secret": app_secret,
            "config_id": config_id,
            "user_token": token,
            "user_token_expires_at": expires_at,
        }
        secret["missing_scopes"] = self.missing_scopes(token)
        return secret, self.list_pages(token)

    @staticmethod
    def missing_scopes(token: str) -> list[str]:
        """Permisos de SCOPES que el token no tiene concedidos."""
        try:
            data = graph_get("me/permissions", token).get("data") or []
        except ApiError:
            return []  # p. ej. token de Página: no se puede comprobar
        granted = {p.get("permission") for p in data if p.get("status") == "granted"}
        return [s for s in SCOPES if s not in granted and s != "public_profile"]

    @staticmethod
    def _long_lived(app_id: str, app_secret: str, token: str) -> tuple[str, str | None]:
        data = get_json(f"{GRAPH}/oauth/access_token", params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": token,
        })
        expires_in = data.get("expires_in")
        expires_at = (now_utc() + timedelta(seconds=int(expires_in))).isoformat() if expires_in else None
        return data["access_token"], expires_at

    @staticmethod
    def list_pages(user_token: str) -> list[dict]:
        ig_fields = "instagram_business_account{id,username,name,profile_picture_url}"
        try:
            data = graph_get("me/accounts", user_token,
                             fields=f"id,name,access_token,{ig_fields}", limit=50)
            pages = list(data.get("data") or [])
        except AuthError:
            raise
        except ApiError:
            pages = []
        if not pages:
            # ¿Es directamente un token de Página?
            try:
                me = graph_get("me", user_token, fields=f"id,name,category,{ig_fields}")
            except ApiError:
                me = {}
            if me.get("category"):
                me["access_token"] = user_token
                pages = [me]
        if not pages:
            raise ApiError(
                "No se encontró ninguna Página de Facebook. Asegúrate de ser administrador "
                "de la Página y de haberla seleccionado al dar permisos."
            )
        return pages

    def select_page(self, secret: dict, page: dict) -> dict:
        ig = page.get("instagram_business_account") or {}
        secret = dict(
            secret,
            page_id=page["id"],
            page_name=page.get("name", ""),
            page_token=page["access_token"],
            ig_user_id=ig.get("id", ""),
            ig_username=ig.get("username", ""),
        )
        self.store.set(SECRET_KEY, secret)
        return secret

    def disconnect(self) -> Callable[[], None] | None:
        """Borra los tokens (conserva App ID/Secret). Devuelve una tarea de revocación remota."""
        secret = self.store.get(SECRET_KEY) or {}
        user_token = secret.get("user_token")
        keep = {k: secret[k] for k in ("app_id", "app_secret", "config_id") if secret.get(k)}
        if keep:
            self.store.set(SECRET_KEY, keep)
        else:
            self.store.delete(SECRET_KEY)
        if not user_token:
            return None

        def revoke() -> None:
            try:
                request_json("DELETE", f"{GRAPH}/me/permissions", params={"access_token": user_token})
            except ApiError as exc:
                log.info("No se pudo revocar el token de Meta: %s", exc)

        return revoke


# ----------------------------------------------------------------------- provider
class MetaProvider:
    def __init__(self, store: SecretStore) -> None:
        self.store = store

    def secret(self) -> dict:
        return self.store.get(SECRET_KEY) or {}

    def is_connected(self, network: str) -> bool:
        s = self.secret()
        if not s.get("page_token"):
            return False
        return network == "facebook" or bool(s.get("ig_user_id"))

    def refresh(self, network: str, state: dict) -> RefreshResult:
        s = self.secret()
        if not s.get("page_token"):
            raise AuthError("Meta no está conectado.")
        if network == "facebook":
            return self._facebook(s, state)
        return self._instagram(s, state)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _daily(network: str, candidates, preferred: str | None,
               fetch: Callable[[str], int | None]) -> tuple[DailyStat, str | None]:
        order = sorted(candidates, key=lambda c: c[0] != preferred)
        last_error: ApiError | None = None
        for metric, label in order:
            try:
                value = fetch(metric)
            except AuthError:
                raise
            except ApiError as exc:
                last_error = exc
                log.debug("Métrica %s no disponible: %s", metric, exc)
                continue
            if value is not None:
                return DailyStat(network, value, label, note=f"Métrica: {metric}"), metric
        note = f"Sin métricas disponibles: {last_error}" if last_error else "Sin datos de las últimas 24 h"
        return DailyStat(network, None, "Visitas", note=note), preferred


    # --------------------------------------------------------------- facebook
    def _facebook(self, s: dict, state: dict) -> RefreshResult:
        token, page_id = s["page_token"], s["page_id"]
        info = graph_get(page_id, token,
                         fields="id,name,username,link,fan_count,followers_count,picture.type(large){url}")
        avatar_url = ((info.get("picture") or {}).get("data") or {}).get("url", "")
        followers = info.get("followers_count", info.get("fan_count"))
        profile = Profile(
            network="facebook",
            id=info["id"],
            name=info.get("name", ""),
            username=info.get("username", ""),
            avatar_url=avatar_url,
            followers=followers,
            url=info.get("link", ""),
        )

        def fetch(metric: str) -> int | None:
            now = now_utc()
            data = graph_get(f"{page_id}/insights", token, metric=metric, period="day",
                             since=int((now - timedelta(days=2)).timestamp()),
                             until=int(now.timestamp()))
            series = data.get("data") or []
            values = series[0].get("values") if series else None
            return _num(values[-1].get("value")) if values else None

        stat, metric = self._daily("facebook", FB_METRICS, state.get("metric"), fetch)
        full = state.get("sync_version") != SYNC_VERSION
        try:
            posts = graph_all(f"{page_id}/feed", token, FULL_MAX_POSTS if full else RECENT_MAX_POSTS,
                              fields="id,message,permalink_url,created_time,"
                                     "comments.limit(0).summary(true),reactions.limit(0).summary(true)")
        except AuthError:
            raise
        except ApiError as exc:
            log.info("No se pudieron leer las publicaciones de Facebook: %s", exc)
            posts = []

        comments, counts = self._fb_comments(page_id, token, posts, {} if full else state.get("counts") or {})
        summary = [{
            "id": p["id"],
            "likes": (((p.get("reactions") or {}).get("summary") or {}).get("total_count")),
            "text": p.get("message", ""),
            "url": p.get("permalink_url", ""),
            "ts": parse_iso(p.get("created_time")),
        } for p in posts]
        activity, likes = activity_events("facebook", "fb", "reacciones", summary, followers, state, full)
        notifications = comments + activity + self._fb_messages(page_id, token, full)
        return RefreshResult("facebook", profile, stat, notifications, avatar=get_bytes(avatar_url),
                             state_update={"metric": metric, "counts": counts, "likes": likes,
                                           "followers": followers, "sync_version": SYNC_VERSION,
                                           "first_sync": full})

    @staticmethod
    def _fb_comments(page_id: str, token: str, posts: list[dict],
                     counts: dict) -> tuple[list[Notification], dict]:
        """Lee comentarios y respuestas solo de las publicaciones cuyo recuento ha cambiado."""
        counts = dict(counts)
        out: list[Notification] = []
        for post in posts:
            total = (((post.get("comments") or {}).get("summary") or {}).get("total_count")) or 0
            if not total or counts.get(post["id"]) == total:
                continue
            try:
                comments = graph_all(f"{post['id']}/comments", token, MAX_COMMENTS_PER_POST,
                                     fields="id,message,created_time,from{id,name},permalink_url,parent{id}",
                                     filter="stream", order="reverse_chronological")
            except AuthError:
                raise
            except ApiError as exc:
                log.debug("Comentarios de %s no disponibles: %s", post["id"], exc)
                continue
            counts[post["id"]] = total
            for c in comments:
                author = c.get("from") or {}
                mine = author.get("id") == page_id
                reply = bool(c.get("parent"))
                if mine:
                    title = "Respondiste a un comentario" if reply else "Comentaste en tu publicación"
                else:
                    who = author.get("name") or "Alguien"
                    title = f"{who} {'respondió a un comentario' if reply else 'comentó tu publicación'}"
                out.append(Notification(
                    id=f"fb:comment:{c['id']}",
                    network="facebook",
                    kind="own_comment" if mine else ("reply" if reply else "comment"),
                    title=title,
                    actor="" if mine else who,
                    body=c.get("message", ""),
                    timestamp=parse_iso(c.get("created_time")),
                    url=c.get("permalink_url") or post.get("permalink_url", ""),
                ))
        return out, counts

    @staticmethod
    def _fb_messages(page_id: str, token: str, full: bool) -> list[Notification]:
        try:
            convs = graph_all(f"{page_id}/conversations", token,
                              FULL_MAX_CONVERSATIONS if full else 10,
                              fields="id,updated_time,snippet,unread_count,link,senders")
        except AuthError:
            raise
        except ApiError as exc:
            log.info("No se pudieron leer los mensajes de la Página: %s", exc)
            return []
        out = []
        for conv in convs:
            senders = [p.get("name") for p in (conv.get("senders") or {}).get("data") or []
                       if p.get("id") != page_id and p.get("name")]
            link = conv.get("link") or ""
            if link.startswith("/"):
                link = "https://www.facebook.com" + link
            updated = conv.get("updated_time", "")
            out.append(Notification(
                id=f"fb:msg:{conv['id']}:{updated}",
                network="facebook",
                kind="message",
                title=f"Mensaje de {', '.join(senders) or 'alguien'}",
                actor=", ".join(senders),
                body=conv.get("snippet", ""),
                timestamp=parse_iso(updated),
                url=link or "https://business.facebook.com/latest/inbox",
            ))
        return out

    # -------------------------------------------------------------- instagram
    def _instagram(self, s: dict, state: dict) -> RefreshResult:
        token, ig_id = s["page_token"], s["ig_user_id"]
        info = graph_get(ig_id, token,
                         fields="id,username,name,profile_picture_url,followers_count,media_count")
        username = info.get("username", "")
        profile = Profile(
            network="instagram",
            id=info["id"],
            name=info.get("name", ""),
            username=username,
            avatar_url=info.get("profile_picture_url", ""),
            followers=info.get("followers_count"),
            posts=info.get("media_count"),
            url=f"https://www.instagram.com/{username}/" if username else "",
        )

        def fetch(metric: str) -> int | None:
            now = now_utc()
            base = dict(metric=metric, period="day",
                        since=int((now - timedelta(days=1)).timestamp()), until=int(now.timestamp()))
            try:
                data = graph_get(f"{ig_id}/insights", token, metric_type="total_value", **base)
            except AuthError:
                raise
            except ApiError:
                data = graph_get(f"{ig_id}/insights", token, **base)  # serie temporal clásica
            series = data.get("data") or []
            if not series:
                return None
            item = series[0]
            if "total_value" in item:
                return _num((item.get("total_value") or {}).get("value"))
            values = item.get("values") or []
            return _num(values[-1].get("value")) if values else None

        stat, metric = self._daily("instagram", IG_METRICS, state.get("metric"), fetch)
        full = state.get("sync_version") != SYNC_VERSION
        try:
            media = graph_all(f"{ig_id}/media", token, FULL_MAX_POSTS if full else RECENT_MAX_POSTS,
                              fields="id,caption,permalink,timestamp,comments_count,like_count")
        except AuthError:
            raise
        except ApiError as exc:
            log.info("No se pudieron leer las publicaciones de Instagram: %s", exc)
            media = []

        comments, counts = self._ig_comments(token, username, media, {} if full else state.get("counts") or {})
        summary = [{
            "id": m["id"],
            "likes": m.get("like_count"),  # ausente si ocultas los «me gusta»
            "text": m.get("caption", ""),
            "url": m.get("permalink", ""),
            "ts": parse_iso(m.get("timestamp")),
        } for m in media]
        activity, likes = activity_events("instagram", "ig", "me gusta", summary,
                                          profile.followers, state, full)
        messages, dm_error = self._ig_messages(s["page_id"], token, ig_id, username, full)
        notifications = comments + activity + messages + self._ig_tags(ig_id, token, full)
        return RefreshResult("instagram", profile, stat, notifications,
                             avatar=get_bytes(profile.avatar_url),
                             state_update={"metric": metric, "counts": counts, "likes": likes,
                                           "followers": profile.followers, "dm_error": dm_error,
                                           "sync_version": SYNC_VERSION, "first_sync": full})

    @staticmethod
    def _ig_comments(token: str, own: str, media: list[dict],
                     counts: dict) -> tuple[list[Notification], dict]:
        """Comentarios y respuestas, solo de las publicaciones cuyo recuento ha cambiado."""
        counts = dict(counts)
        out: list[Notification] = []

        def add(c: dict, permalink: str, reply: bool) -> None:
            who = c.get("username") or "alguien"
            mine = bool(own) and who == own
            if mine:
                title = "Respondiste a un comentario" if reply else "Comentaste en tu publicación"
            else:
                title = f"@{who} {'respondió a un comentario' if reply else 'comentó tu publicación'}"
            out.append(Notification(
                id=f"ig:comment:{c['id']}",
                network="instagram",
                kind="own_comment" if mine else ("reply" if reply else "comment"),
                title=title,
                actor="" if mine else f"@{who}",
                body=c.get("text", ""),
                timestamp=parse_iso(c.get("timestamp")),
                url=permalink,
            ))

        for m in media:
            total = m.get("comments_count") or 0
            if not total or counts.get(m["id"]) == total:
                continue
            try:
                comments = graph_all(f"{m['id']}/comments", token, MAX_COMMENTS_PER_POST,
                                     fields="id,text,username,timestamp,"
                                            "replies{id,text,username,timestamp}")
            except AuthError:
                raise
            except ApiError as exc:
                log.debug("Comentarios de %s no disponibles: %s", m["id"], exc)
                continue
            counts[m["id"]] = total
            for c in comments:
                add(c, m.get("permalink", ""), False)
                for r in (c.get("replies") or {}).get("data") or []:
                    add(r, m.get("permalink", ""), True)
        return out, counts

    @staticmethod
    def _ig_messages(page_id: str, token: str, ig_id: str, own: str,
                     full: bool) -> tuple[list[Notification], str]:
        """Mensajes directos de Instagram (requiere instagram_manage_messages)."""
        try:
            convs = graph_all(f"{page_id}/conversations", token,
                              FULL_MAX_CONVERSATIONS if full else 10, platform="instagram",
                              fields="id,updated_time,participants,"
                                     "messages.limit(1){id,message,from,created_time}")
        except AuthError:
            raise
        except ApiError as exc:
            log.info("No se pudieron leer los mensajes directos de Instagram: %s", exc)
            return [], str(exc)
        out = []
        for conv in convs:
            msgs = (conv.get("messages") or {}).get("data") or []
            last = msgs[0] if msgs else {}
            sender = last.get("from") or {}
            others = [p.get("username") or p.get("name") for p in (conv.get("participants") or {}).get("data") or []
                      if p.get("id") != ig_id and (p.get("username") or p.get("name")) != own]
            other = next((o for o in others if o), "alguien")
            mine = sender.get("id") == ig_id or (own and sender.get("username") == own)
            updated = conv.get("updated_time") or last.get("created_time", "")
            out.append(Notification(
                id=f"ig:msg:{conv['id']}:{updated}",
                network="instagram",
                kind="own_message" if mine else "message",
                title=f"Le escribiste a @{other}" if mine else f"Mensaje de @{sender.get('username') or other}",
                actor="" if mine else f"@{sender.get('username') or other}",
                body=last.get("message", "") or "(archivo adjunto)",
                timestamp=parse_iso(updated),
                url="https://www.instagram.com/direct/inbox/",
            ))
        return out, ""

    @staticmethod
    def _ig_tags(ig_id: str, token: str, full: bool) -> list[Notification]:
        try:
            tags = graph_all(f"{ig_id}/tags", token, FULL_MAX_TAGS if full else 10,
                             fields="id,caption,permalink,timestamp,username")
        except AuthError:
            raise
        except ApiError as exc:
            log.info("No se pudieron leer las etiquetas de Instagram: %s", exc)
            return []
        return [
            Notification(
                id=f"ig:tag:{t['id']}",
                network="instagram",
                kind="mention",
                title=f"@{t.get('username') or 'alguien'} te ha etiquetado",
                actor=f"@{t.get('username') or 'alguien'}",
                body=t.get("caption", "") or "",
                timestamp=parse_iso(t.get("timestamp")),
                url=t.get("permalink", ""),
            )
            for t in tags
        ]


def _snippet(text: str) -> str:
    text = " ".join((text or "").split())
    if not text:
        return "Tu publicación"
    return f"«{text[:80]}{'…' if len(text) > 80 else ''}»"


def activity_events(network: str, prefix: str, noun: str, posts: list[dict], followers,
                    state: dict, full: bool) -> tuple[list[Notification], dict]:
    """«Me gusta»/reacciones y seguidores: la API solo da totales, así que se comparan
    con los de la actualización anterior.

    En la primera sincronización se crea una entrada por publicación que ya tenga «me gusta».
    """
    now = now_utc()
    prev = {} if full else dict(state.get("likes") or {})
    likes = dict(prev)
    out: list[Notification] = []
    for p in posts:
        n = p.get("likes")
        if n is None:
            continue
        n = int(n)
        likes[p["id"]] = n
        if full:
            if n > 0:
                out.append(Notification(
                    id=f"{prefix}:likes:{p['id']}", network=network, kind="like",
                    title=f"{n} {noun} en tu publicación", body=_snippet(p.get("text", "")),
                    timestamp=p["ts"], url=p.get("url", ""),
                ))
            continue
        gained = n - prev.get(p["id"], 0)
        if gained > 0:
            out.append(Notification(
                id=f"{prefix}:like:{p['id']}:{now.isoformat()}", network=network, kind="like",
                title=f"+{gained} {noun} en tu publicación", body=_snippet(p.get("text", "")),
                timestamp=now, url=p.get("url", ""),
            ))
    before = state.get("followers")
    if not full and isinstance(before, int) and isinstance(followers, int) and followers > before:
        d = followers - before
        out.append(Notification(
            id=f"{prefix}:follower:{now.isoformat()}", network=network, kind="follower",
            title=f"{d} seguidor{'es' if d > 1 else ''} nuevo{'s' if d > 1 else ''}",
            body=f"Ahora tienes {followers:,} seguidor{'es' if followers != 1 else ''}.".replace(",", "."),
            timestamp=now,
        ))
    return out, likes
