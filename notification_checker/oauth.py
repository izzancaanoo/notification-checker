"""Servidor local de un solo uso para recibir el redirect OAuth, y utilidades PKCE."""

from __future__ import annotations

import base64
import hashlib
import html
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlparse

from .net import ApiError

_PAGE = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>Notification Checker</title>
<style>
body{{margin:0;height:100vh;display:grid;place-items:center;background:#0d0f14;color:#eceef4;
font-family:system-ui,sans-serif}}
.c{{text-align:center;padding:40px 48px;border-radius:20px;background:#151821;border:1px solid #252a37}}
h1{{margin:0 0 8px;font-size:26px;background:linear-gradient(90deg,#a78bfa,#f472b6);
-webkit-background-clip:text;background-clip:text;color:transparent}}
p{{color:#8a90a2;margin:0}}
</style></head><body><div class="c"><h1>{title}</h1><p>{text}</p></div></body></html>"""


class Cancelled(Exception):
    """El usuario canceló el inicio de sesión."""


def pkce_pair(hex_challenge: bool = False) -> tuple[str, str]:
    """Devuelve (code_verifier, code_challenge) con método S256.

    TikTok Desktop exige el SHA-256 codificado en hexadecimal; el estándar (RFC 7636)
    usa base64url sin relleno.
    """
    verifier = secrets.token_urlsafe(64)[:86]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    if hex_challenge:
        challenge = digest.hex()
    else:
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class CallbackServer:
    """Escucha solo en 127.0.0.1 hasta recibir la redirección de autorización."""

    def __init__(self, port: int, path: str):
        self.port = port
        self.path = "/" + path.strip("/")
        self._server: HTTPServer | None = None

    def _handler(self):
        cb_path = self.path.rstrip("/")

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 (nombre impuesto por http.server)
                parsed = urlparse(self.path)
                if parsed.path.rstrip("/") != cb_path:
                    self.send_response(404)
                    self.end_headers()
                    return
                params = dict(parse_qsl(parsed.query))
                self.server.result = params  # type: ignore[attr-defined]
                if "code" in params and "error" not in params:
                    title, text = "¡Listo!", "Ya puedes cerrar esta pestaña y volver a la app."
                else:
                    reason = params.get("error_description") or params.get("error") or "desconocido"
                    title, text = "Autorización cancelada", html.escape(reason)
                body = _PAGE.format(title=title, text=text).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):  # silencia el log (contendría el code)
                pass

        return Handler

    def __enter__(self) -> "CallbackServer":
        try:
            self._server = HTTPServer(("127.0.0.1", self.port), self._handler())
        except OSError as exc:
            raise ApiError(
                f"No se pudo abrir el puerto local {self.port} ({exc.strerror}). "
                "¿Hay otro inicio de sesión en curso?"
            ) from None
        self._server.timeout = 0.5
        self._server.result = None  # type: ignore[attr-defined]
        return self

    def __exit__(self, *exc) -> None:
        if self._server:
            self._server.server_close()

    def wait(self, expected_state: str, cancel: threading.Event | None = None,
             timeout: float = 300) -> dict:
        assert self._server is not None
        deadline = time.monotonic() + timeout
        while self._server.result is None:  # type: ignore[attr-defined]
            if cancel is not None and cancel.is_set():
                raise Cancelled("Inicio de sesión cancelado.")
            if time.monotonic() > deadline:
                raise ApiError("Se agotó el tiempo de espera de la autorización (5 min).")
            self._server.handle_request()
        params: dict = self._server.result  # type: ignore[attr-defined]
        if params.get("error"):
            reason = params.get("error_description") or params.get("error_reason") or params["error"]
            raise ApiError(f"Autorización denegada: {reason}")
        if not secrets.compare_digest(params.get("state", ""), expected_state):
            raise ApiError("Respuesta de autorización no válida (el parámetro state no coincide).")
        if not params.get("code"):
            raise ApiError("No se recibió el código de autorización.")
        return params
