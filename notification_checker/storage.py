"""Almacenamiento: secretos en el llavero del sistema y estado no secreto en JSON.

* Tokens, App Secret y Client Secret -> llavero del sistema mediante `keyring`
  (Secret Service en Linux, Administrador de credenciales en Windows). Nunca se escriben
  en disco en claro.
* Caché de perfiles, estadísticas y notificaciones -> ~/.local/share/notification-checker
  (en Windows, %LOCALAPPDATA%\\notification-checker) con permisos 0600 (carpeta 0700).
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from . import APP_ID

log = logging.getLogger(__name__)


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path(default).expanduser()


if os.name == "nt":
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path("~/AppData/Local").expanduser()) / APP_ID
else:
    DATA_DIR = _xdg("XDG_DATA_HOME", "~/.local/share") / APP_ID

# El Administrador de credenciales de Windows admite ~2,5 KB por secreto (en UTF-16):
# los valores largos se guardan en varios trozos.
CHUNK_CHARS = 1000
_CHUNK_TAG = "__chunks__:"


def ensure_private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def write_private(path: Path, data: bytes) -> None:
    """Escritura atómica con permisos 0600."""
    ensure_private_dir(path.parent)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class SecretStoreError(RuntimeError):
    pass


_INSECURE_BACKENDS = ("plaintext", "null", "fail", "encryptedkeyring")


class SecretStore:
    """Guarda diccionarios JSON en el llavero del sistema."""

    SERVICE = APP_ID

    def __init__(self) -> None:
        self._cache: dict[str, dict | None] = {}
        self._lock = threading.Lock()
        self._keyring = None
        self.error = ""
        self.backend_name = ""
        try:
            import keyring

            backend = keyring.get_keyring()
            cls_name = type(backend).__name__
            module = type(backend).__module__
            self.backend_name = _friendly_backend(module, cls_name)
            if any(bad in cls_name.lower() or bad in module.lower() for bad in _INSECURE_BACKENDS):
                raise SecretStoreError(
                    f"El backend de keyring «{module}.{cls_name}» no es seguro o no está disponible."
                )
            backend.get_password(self.SERVICE, "__probe__")
            self._keyring = keyring
        except SecretStoreError as exc:
            self.error = str(exc)
        except Exception as exc:  # ImportError, errores de D-Bus, llavero bloqueado...
            self.error = f"No se pudo acceder al llavero del sistema: {exc}"
        if self.error:
            log.warning(self.error)

    @property
    def available(self) -> bool:
        return self._keyring is not None

    def _require(self):
        if self._keyring is None:
            raise SecretStoreError(
                self.error
                or "No hay llavero disponible. Instala gnome-keyring o kwallet (Secret Service)."
            )
        return self._keyring

    def get(self, key: str) -> dict | None:
        with self._lock:
            if key in self._cache:
                value = self._cache[key]
                return dict(value) if value else None
            if self._keyring is None:
                return None
            try:
                raw = self._read(key)
                value = json.loads(raw) if raw else None
            except Exception as exc:
                log.warning("No se pudo leer «%s» del llavero: %s", key, exc)
                return None
            self._cache[key] = value
            return dict(value) if value else None

    def set(self, key: str, value: dict) -> None:
        kr = self._require()
        with self._lock:
            try:
                self._write(kr, key, json.dumps(value))
            except Exception as exc:
                raise SecretStoreError(f"No se pudo guardar en el llavero: {exc}") from None
            self._cache[key] = dict(value)

    def delete(self, key: str) -> None:
        kr = self._require()
        with self._lock:
            self._delete_chunks(kr, key)
            try:
                kr.delete_password(self.SERVICE, key)
            except Exception:  # PasswordDeleteError si no existía
                pass
            self._cache[key] = None

    # ------------------------------------------------- valores en varios trozos
    def _read(self, key: str) -> str | None:
        raw = self._keyring.get_password(self.SERVICE, key)
        if raw and raw.startswith(_CHUNK_TAG):
            count = int(raw[len(_CHUNK_TAG):])
            parts = [self._keyring.get_password(self.SERVICE, f"{key}#{i}") for i in range(count)]
            if any(p is None for p in parts):
                raise SecretStoreError(f"Faltan trozos de «{key}» en el llavero.")
            raw = "".join(parts)
        return raw

    def _write(self, kr, key: str, raw: str) -> None:
        self._delete_chunks(kr, key)
        if os.name != "nt" or len(raw) <= CHUNK_CHARS:
            kr.set_password(self.SERVICE, key, raw)
            return
        parts = [raw[i:i + CHUNK_CHARS] for i in range(0, len(raw), CHUNK_CHARS)]
        for i, part in enumerate(parts):
            kr.set_password(self.SERVICE, f"{key}#{i}", part)
        kr.set_password(self.SERVICE, key, f"{_CHUNK_TAG}{len(parts)}")

    def _delete_chunks(self, kr, key: str) -> None:
        try:
            raw = kr.get_password(self.SERVICE, key)
        except Exception:
            return
        if raw and raw.startswith(_CHUNK_TAG):
            for i in range(int(raw[len(_CHUNK_TAG):])):
                try:
                    kr.delete_password(self.SERVICE, f"{key}#{i}")
                except Exception:
                    pass


def _friendly_backend(module: str, cls_name: str) -> str:
    m = module.lower()
    if "secretservice" in m or "libsecret" in m:
        return "Secret Service (GNOME Keyring / KWallet)"
    if "kwallet" in m:
        return "KWallet"
    if "windows" in m or "winvault" in cls_name.lower():
        return "Administrador de credenciales de Windows"
    if "chainer" in m:
        return "Llavero del sistema"
    return f"{module}.{cls_name}"


class StateFile:
    """Estado no secreto (caché) en JSON con permisos privados."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DATA_DIR / "state.json"
        self.data: dict[str, Any] = self._load()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("Estado corrupto, se ignora: %s", exc)
            return {}

    def save(self) -> None:
        payload = json.dumps(self.data, ensure_ascii=False, separators=(",", ":"))
        try:
            write_private(self.path, payload.encode("utf-8"))
        except OSError as exc:
            log.error("No se pudo guardar el estado: %s", exc)

    # Avatares en caché para que el arranque sea instantáneo.
    def avatar_path(self, network: str) -> Path:
        return self.path.parent / "avatars" / f"{network}.img"

    def save_avatar(self, network: str, data: bytes) -> None:
        try:
            write_private(self.avatar_path(network), data)
        except OSError as exc:
            log.debug("No se pudo guardar el avatar: %s", exc)

    def load_avatar(self, network: str) -> bytes | None:
        try:
            return self.avatar_path(network).read_bytes()
        except OSError:
            return None

    def delete_avatar(self, network: str) -> None:
        try:
            self.avatar_path(network).unlink()
        except OSError:
            pass
