"""Cliente HTTP mínimo (stdlib) con errores legibles.

Nunca incluye la URL en los mensajes de error para no filtrar tokens en logs.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

log = logging.getLogger(__name__)

USER_AGENT = "NotificationChecker/1.0"
TIMEOUT = 20
MAX_IMAGE_BYTES = 4 * 1024 * 1024


class ApiError(Exception):
    def __init__(self, message: str, *, status: int | None = None, code: Any = None):
        super().__init__(message)
        self.status = status
        self.code = code


class AuthError(ApiError):
    """El token ya no es válido: hay que volver a conectar la cuenta."""


class InvalidCredentials(ApiError):
    """El App ID / Client key o su secreto no son correctos."""


def _parse(raw: bytes) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"_raw": raw[:300].decode("utf-8", "replace")}


def error_info(payload: Any) -> tuple[str | None, Any]:
    """Extrae (mensaje, código) de respuestas de error de Meta o TikTok."""
    if not isinstance(payload, dict):
        return None, None
    err = payload.get("error")
    if isinstance(err, dict):
        msg = err.get("error_user_msg") or err.get("message") or err.get("error_description")
        return msg, err.get("code")
    if isinstance(err, str):
        return payload.get("error_description") or err, err
    return None, None


def request_json(
    method: str,
    url: str,
    *,
    params: dict | None = None,
    form: dict | None = None,
    json_body: Any = None,
    headers: dict | None = None,
    timeout: float = TIMEOUT,
) -> Any:
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    body = None
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif json_body is not None:
        body = json.dumps(json_body).encode()
        hdrs["Content-Type"] = "application/json; charset=UTF-8"

    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return _parse(resp.read())
    except urllib.error.HTTPError as exc:
        payload = _parse(exc.read())
        msg, code = error_info(payload)
        raise ApiError(msg or f"Error HTTP {exc.code}", status=exc.code, code=code) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"No se pudo conectar con el servidor ({exc.reason}).") from None
    except (TimeoutError, OSError) as exc:
        raise ApiError(f"Error de red: {exc}") from None


def get_json(url: str, **kwargs) -> Any:
    return request_json("GET", url, **kwargs)


def get_bytes(url: str, timeout: float = 15) -> bytes | None:
    """Descarga una imagen (avatar). Devuelve None ante cualquier problema."""
    if not url or not url.startswith("https://"):
        return None
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(MAX_IMAGE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        log.debug("No se pudo descargar el avatar: %s", exc)
        return None
    return data if len(data) <= MAX_IMAGE_BYTES else None
