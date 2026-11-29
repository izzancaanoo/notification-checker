"""TikTok vía Login Kit (Desktop) + Display API v2.

La Display API no ofrece visitas al perfil ni notificaciones, así que:
* «Visitas 24 h» = visualizaciones de vídeo ganadas en 24 h, calculadas comparando
  instantáneas locales del contador de vistas de cada vídeo (marcado como estimado).
* Notificaciones = actividad detectada entre actualizaciones (nuevos seguidores,
  comentarios y «me gusta»).
"""

from __future__ import annotations

import logging
import secrets
import threading
import webbrowser
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import urlencode

from ..models import SYNC_VERSION, DailyStat, Notification, Profile, RefreshResult, now_utc, parse_iso
from ..net import ApiError, AuthError, InvalidCredentials, get_bytes, request_json
from ..oauth import CallbackServer, pkce_pair
from ..storage import SecretStore

log = logging.getLogger(__name__)

AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
REVOKE_URL = "https://open.tiktokapis.com/v2/oauth/revoke/"
API = "https://open.tiktokapis.com/v2"

REDIRECT_PORT = 8766
REDIRECT_PATH = "/tiktok/callback/"
REDIRECT_URI = f"http://localhost:{REDIRECT_PORT}{REDIRECT_PATH}"
SCOPES = "user.info.basic,user.info.profile,user.info.stats,video.list"

USER_FIELDS_FULL = ("open_id,avatar_url,display_name,username,profile_deep_link,"
                    "follower_count,following_count,likes_count,video_count")
USER_FIELDS_BASIC = "open_id,avatar_url,display_name"
VIDEO_FIELDS = "id,title,video_description,create_time,share_url,view_count,like_count,comment_count"
MAX_VIDEO_PAGES = 10  # 20 vídeos por página

SECRET_KEY = "tiktok"
_AUTH_CODES = {"access_token_invalid", "invalid_grant", "token_expired"}


def _check(data: dict) -> dict:
    err = data.get("error")
    if isinstance(err, dict) and err.get("code") not in (None, "", "ok"):
        code = err.get("code")
        msg = err.get("message") or code
        if code in _AUTH_CODES:
            raise AuthError("La sesión de TikTok ha caducado. Vuelve a conectar la cuenta.", code=code)
        raise ApiError(f"TikTok: {msg}", code=code)
    if isinstance(err, str) and err:
        if err in _AUTH_CODES:
            raise AuthError("La sesión de TikTok ha caducado. Vuelve a conectar la cuenta.", code=err)
        raise ApiError(f"TikTok: {data.get('error_description') or err}", code=err)
    return data


def _token_secret(client_key: str, client_secret: str, token: dict) -> dict:
    now = now_utc()
    return {
        "client_key": client_key,
        "client_secret": client_secret,
        "access_token": token["access_token"],
        "refresh_token": token.get("refresh_token", ""),
        "open_id": token.get("open_id", ""),
        "scope": token.get("scope", ""),
        "expires_at": (now + timedelta(seconds=int(token.get("expires_in", 86400)))).isoformat(),
        "refresh_expires_at": (now + timedelta(
            seconds=int(token.get("refresh_expires_in", 365 * 86400)))).isoformat(),
    }


class TikTokAuth:
    def __init__(self, store: SecretStore) -> None:
        self.store = store

    @staticmethod
    def verify_app(client_key: str, client_secret: str) -> str:
        """Comprueba las claves pidiendo un token de cliente (client_credentials)."""
        try:
            data = request_json("POST", TOKEN_URL, form={
                "client_key": client_key,
                "client_secret": client_secret,
                "grant_type": "client_credentials",
            })
        except ApiError as exc:
            if exc.status in (400, 401, 403):
                raise InvalidCredentials(str(exc), status=exc.status, code=exc.code) from None
            raise
        err = data.get("error")
        if isinstance(err, str) and err:
            raise InvalidCredentials(data.get("error_description") or err, code=err)
        return client_key[:6] + "…"

    def login(self, client_key: str, client_secret: str,
              cancel: threading.Event | None = None) -> dict:
        verifier, challenge = pkce_pair(hex_challenge=True)  # TikTok Desktop: hex(SHA256)
        state = secrets.token_urlsafe(24)
        params = {
            "client_key": client_key,
            "scope": SCOPES,
            "response_type": "code",
            "redirect_uri": REDIRECT_URI,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        with CallbackServer(REDIRECT_PORT, REDIRECT_PATH) as server:
            webbrowser.open(f"{AUTH_URL}?{urlencode(params)}")
            result = server.wait(state, cancel)

        token = _check(request_json("POST", TOKEN_URL, form={
            "client_key": client_key,
            "client_secret": client_secret,
            "code": result["code"],
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
            "code_verifier": verifier,
        }))
        secret = _token_secret(client_key, client_secret, token)
        self.store.set(SECRET_KEY, secret)
        return secret

    def disconnect(self) -> Callable[[], None] | None:
        secret = self.store.get(SECRET_KEY) or {}
        keep = {k: secret[k] for k in ("client_key", "client_secret") if secret.get(k)}
        if keep:
            self.store.set(SECRET_KEY, keep)
        else:
            self.store.delete(SECRET_KEY)
        if not secret.get("access_token"):
            return None

        def revoke() -> None:
            try:
                request_json("POST", REVOKE_URL, form={
                    "client_key": secret.get("client_key", ""),
                    "client_secret": secret.get("client_secret", ""),
                    "token": secret["access_token"],
                })
            except ApiError as exc:
                log.info("No se pudo revocar el token de TikTok: %s", exc)

        return revoke


class TikTokProvider:
    def __init__(self, store: SecretStore) -> None:
        self.store = store
        self._lock = threading.Lock()

    def is_connected(self, network: str = "tiktok") -> bool:
        s = self.store.get(SECRET_KEY)
        return bool(s and s.get("access_token"))

    # ------------------------------------------------------------------ token
    def _token(self) -> str:
        with self._lock:
            s = self.store.get(SECRET_KEY) or {}
            if not s.get("access_token"):
                raise AuthError("TikTok no está conectado.")
            now = now_utc()
            if parse_iso(s.get("expires_at")) - now > timedelta(minutes=5):
                return s["access_token"]
            if not s.get("refresh_token") or parse_iso(s.get("refresh_expires_at")) <= now:
                raise AuthError("La sesión de TikTok ha caducado. Vuelve a conectar la cuenta.")
            token = _check(request_json("POST", TOKEN_URL, form={
                "client_key": s["client_key"],
                "client_secret": s["client_secret"],
                "grant_type": "refresh_token",
                "refresh_token": s["refresh_token"],
            }))
            s = _token_secret(s["client_key"], s["client_secret"], token)
            self.store.set(SECRET_KEY, s)
            return s["access_token"]

    def _api(self, method: str, path: str, token: str, **kwargs) -> dict:
        data = request_json(method, f"{API}/{path}",
                            headers={"Authorization": f"Bearer {token}"}, **kwargs)
        return _check(data)

    def _user(self, token: str) -> dict:
        try:
            data = self._api("GET", "user/info/", token, params={"fields": USER_FIELDS_FULL})
        except AuthError:
            raise
        except ApiError as exc:
            if exc.code != "scope_not_authorized":
                raise
            data = self._api("GET", "user/info/", token, params={"fields": USER_FIELDS_BASIC})
        return (data.get("data") or {}).get("user") or {}

    def _videos(self, token: str) -> list[dict]:
        videos: list[dict] = []
        cursor = None
        for _ in range(MAX_VIDEO_PAGES):
            body = {"max_count": 20}
            if cursor:
                body["cursor"] = cursor
            try:
                data = self._api("POST", "video/list/", token,
                                 params={"fields": VIDEO_FIELDS}, json_body=body).get("data") or {}
            except AuthError:
                raise
            except ApiError as exc:
                log.info("No se pudo listar los vídeos de TikTok: %s", exc)
                break
            videos.extend(data.get("videos") or [])
            if not data.get("has_more"):
                break
            cursor = data.get("cursor")
        return videos

    # ---------------------------------------------------------------- refresh
    def refresh(self, network: str, state: dict) -> RefreshResult:
        token = self._token()
        user = self._user(token)
        videos = self._videos(token)
        now = now_utc()

        snap = {
            "ts": now.isoformat(),
            "followers": user.get("follower_count"),
            "likes": user.get("likes_count"),
            "videos": {
                v["id"]: {
                    "views": int(v.get("view_count") or 0),
                    "likes": int(v.get("like_count") or 0),
                    "comments": int(v.get("comment_count") or 0),
                    "title": (v.get("title") or v.get("video_description") or "").strip(),
                    "url": v.get("share_url", ""),
                    "created": int(v.get("create_time") or 0),
                }
                for v in videos if v.get("id")
            },
        }

        events = list(state.get("events") or [])
        if state.get("last"):
            events = [n.to_dict() for n in self._diff(state["last"], snap)] + events
        first_sync = state.get("sync_version") != SYNC_VERSION
        if first_sync:
            known = {e.get("id") for e in events}
            events += [n.to_dict() for n in self._existing(snap) if n.id not in known]
        events = events[:500]

        history = list(state.get("history") or [])
        stat = self._daily(history, snap)
        if not history or now - parse_iso(history[-1]["ts"]) >= timedelta(hours=1):
            history.append({"ts": snap["ts"],
                            "views": {vid: v["views"] for vid, v in snap["videos"].items()}})
        history = [h for h in history if now - parse_iso(h["ts"]) <= timedelta(hours=50)]

        username = user.get("username", "")
        profile = Profile(
            network="tiktok",
            id=user.get("open_id", ""),
            name=user.get("display_name", ""),
            username=username,
            avatar_url=user.get("avatar_url", ""),
            followers=user.get("follower_count"),
            posts=user.get("video_count"),
            url=user.get("profile_deep_link") or (f"https://www.tiktok.com/@{username}" if username else ""),
        )
        return RefreshResult(
            "tiktok", profile, stat,
            [Notification.from_dict(e) for e in events],
            avatar=get_bytes(profile.avatar_url),
            state_update={"last": snap, "history": history, "events": events,
                          "sync_version": SYNC_VERSION, "first_sync": first_sync},
        )

    @staticmethod
    def _existing(snap: dict) -> list[Notification]:
        """Primera sincronización: entradas por cada vídeo que ya tiene comentarios o «me gusta».

        La Display API no da el texto de los comentarios, solo cuántos hay.
        """
        out = []
        for vid, v in snap["videos"].items():
            created = datetime.fromtimestamp(v.get("created") or 0, timezone.utc) \
                if v.get("created") else parse_iso(snap["ts"])
            views = f"{v.get('views', 0):,}".replace(",", ".")
            body = f"«{(v.get('title') or '')[:80] or 'Sin título'}» · {views} visualizaciones"
            n = v.get("comments", 0)
            if n > 0:
                out.append(Notification(
                    id=f"tt:video:{vid}", network="tiktok", kind="comment",
                    title=f"{n} comentario{'s' if n != 1 else ''} en tu vídeo",
                    body=body, timestamp=created, url=v.get("url", ""),
                ))
            likes = v.get("likes", 0)
            if likes > 0:
                out.append(Notification(
                    id=f"tt:likes:{vid}", network="tiktok", kind="like",
                    title=f"{likes} me gusta en tu vídeo",
                    body=body, timestamp=created, url=v.get("url", ""),
                ))
        return out

    @staticmethod
    def _daily(history: list[dict], snap: dict) -> DailyStat:
        """Visualizaciones de vídeo de las últimas 24 h.

        * Vídeos publicados en las últimas 24 h: todas sus visualizaciones (dato exacto).
        * Vídeos anteriores: lo ganado desde la instantánea de hace ~24 h. Mientras no haya
          24 h de histórico, se cuenta lo ganado desde la instantánea más antigua.
        """
        label = "Visualizaciones de vídeos en 24 h"
        now = parse_iso(snap["ts"])
        cutoff = (now - timedelta(hours=24)).timestamp()
        base = None
        for h in history:  # orden cronológico
            if parse_iso(h["ts"]).timestamp() <= cutoff:
                base = h
        if base is None and history:
            base = history[0]
        prev = (base or {}).get("views") or {}
        hours = (now - parse_iso(base["ts"])).total_seconds() / 3600 if base else 0.0

        fresh = older = 0
        fresh_count = 0
        for vid, v in snap["videos"].items():
            if v.get("created", 0) >= cutoff:
                fresh += v["views"]
                fresh_count += 1
            elif vid in prev:
                older += max(0, v["views"] - prev[vid])
        total = fresh + older

        parts = []
        if fresh_count:
            parts.append(f"{fresh} de {fresh_count} vídeo{'s' if fresh_count > 1 else ''} publicado"
                         f"{'s' if fresh_count > 1 else ''} hoy")
        if hours >= 23:
            parts.append(f"{older} ganadas por vídeos anteriores")
            approximate = False
        elif base is not None and hours >= 0.25:
            span = f"{hours:.0f} h" if hours >= 1 else f"{int(hours * 60)} min"
            parts.append(f"{older} ganadas por vídeos anteriores en los últimos {span} "
                         "(la app empezó a medirlos hace poco; mañana la cifra será completa)")
            approximate = True
        else:
            parts.append("los vídeos anteriores se contarán cuando haya unas horas de histórico")
            approximate = True
        return DailyStat("tiktok", total, label, approximate, "; ".join(parts).capitalize() + ".")

    @staticmethod
    def _diff(last: dict, snap: dict) -> list[Notification]:
        ts = parse_iso(snap["ts"])
        out: list[Notification] = []
        f_old, f_new = last.get("followers"), snap.get("followers")
        if isinstance(f_old, int) and isinstance(f_new, int) and f_new > f_old:
            d = f_new - f_old
            out.append(Notification(
                id=f"tt:follower:{snap['ts']}", network="tiktok", kind="follower",
                title=f"{d} seguidor{'es' if d > 1 else ''} nuevo{'s' if d > 1 else ''}",
                body=f"Ahora tienes {f_new:,} seguidor{'es' if f_new != 1 else ''}.".replace(",", "."),
                timestamp=ts, url="",
            ))
        old_videos = last.get("videos") or {}
        likes_gained = 0
        for vid, v in snap["videos"].items():
            old = old_videos.get(vid)
            if not old:
                continue
            dc = v["comments"] - old.get("comments", 0)
            if dc > 0:
                out.append(Notification(
                    id=f"tt:comment:{vid}:{snap['ts']}", network="tiktok", kind="comment",
                    title=f"{dc} comentario{'s' if dc > 1 else ''} nuevo{'s' if dc > 1 else ''}",
                    body=f"En «{v['title'][:80] or 'tu vídeo'}»",
                    timestamp=ts, url=v.get("url", ""),
                ))
            likes_gained += max(0, v["likes"] - old.get("likes", 0))
        if likes_gained:
            out.append(Notification(
                id=f"tt:like:{snap['ts']}", network="tiktok", kind="like",
                title=f"+{likes_gained} me gusta en tus vídeos",
                body="Desde la última actualización.",
                timestamp=ts, url="",
            ))
        return out
