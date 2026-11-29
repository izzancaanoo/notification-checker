"""Comprobación e instalación de nuevas versiones publicadas en GitHub.

No depende de Qt: la interfaz lo ejecuta en un hilo de trabajo.

Cómo se instala depende de cómo se instaló la app:
- paquete de Arch (pacman): se descarga el `.pkg.tar.zst` de la release y se instala con
  `pkexec pacman -U` (el sistema pide la contraseña en una ventana);
- pipx o un entorno virtual: se descarga el `.whl` y se instala con pipx o pip;
- Windows (`.exe` de PyInstaller): se descarga el `.exe` nuevo, el actual se renombra a
  `.old.exe` (Windows permite renombrar un ejecutable en uso) y el nuevo ocupa su lugar;
- código fuente: no se instala nada, se ofrece abrir la página de la release.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import __version__
from .net import USER_AGENT, ApiError, get_json

log = logging.getLogger(__name__)

REPO = "izzancaanoo/notification-checker"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
MAX_DOWNLOAD = 200 * 1024 * 1024
PACKAGE_DIR = Path(__file__).resolve().parent


class UpdateError(Exception):
    pass


@dataclass
class Asset:
    name: str
    url: str
    size: int = 0
    sha256: str = ""  # GitHub lo publica como «digest: sha256:…»


@dataclass
class Release:
    version: str
    tag: str
    notes: str
    page: str
    assets: list[Asset] = field(default_factory=list)


# ------------------------------------------------------------------ versiones
def parse_version(text: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", (text or "").split("-", 1)[0].split("+", 1)[0])
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(candidate: str, current: str = __version__) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def latest_release() -> Release:
    data = get_json(LATEST_URL, headers={"Accept": "application/vnd.github+json"}, timeout=10)
    tag = data.get("tag_name") or ""
    if not tag:
        raise UpdateError("GitHub no ha devuelto ninguna versión publicada.")
    assets = []
    for a in data.get("assets") or []:
        digest = a.get("digest") or ""
        assets.append(Asset(
            name=a.get("name", ""),
            url=a.get("browser_download_url", ""),
            size=int(a.get("size") or 0),
            sha256=digest.split(":", 1)[1] if digest.startswith("sha256:") else "",
        ))
    return Release(version=tag.lstrip("vV"), tag=tag, notes=data.get("body") or "",
                   page=data.get("html_url") or RELEASES_PAGE, assets=assets)


def check_for_update() -> Release | None:
    """La release más reciente si es más nueva que la instalada; si no, None."""
    release = latest_release()
    return release if is_newer(release.version) else None


def clean_notes(markdown: str) -> str:
    """Quita las imágenes (no se cargan en el diálogo) y espacios sobrantes."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown or "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ------------------------------------------------------- método de instalación
def is_frozen_exe() -> bool:
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def install_method() -> str:
    """'exe', 'pacman', 'pipx', 'pip' o 'source'."""
    if is_frozen_exe():
        return "exe"
    if shutil.which("pacman"):
        try:
            owned = subprocess.run(["pacman", "-Qqo", str(PACKAGE_DIR / "__init__.py")],
                                   capture_output=True, text=True, timeout=10)
            if owned.returncode == 0 and owned.stdout.strip():
                return "pacman"
        except (OSError, subprocess.SubprocessError):
            pass
    if "site-packages" not in PACKAGE_DIR.parts:
        return "source"
    if "pipx" in Path(sys.prefix).parts and shutil.which("pipx"):
        return "pipx"
    if sys.prefix != sys.base_prefix:
        return "pip"
    return "source"


def pick_asset(release: Release, method: str) -> Asset | None:
    suffix = {"pacman": ".pkg.tar.zst", "pipx": ".whl", "pip": ".whl", "exe": "-windows.exe"}.get(method)
    if not suffix:
        return None
    return next((a for a in release.assets if a.name.endswith(suffix) and a.url.startswith("https://")),
                None)


def can_install(release: Release, method: str) -> bool:
    if pick_asset(release, method) is None:
        return False
    if method == "pacman":
        return bool(shutil.which("pkexec"))
    return True


# ------------------------------------------------------------ instalación
def download(asset: Asset, progress: Callable[[int, int], None] | None = None) -> Path:
    if "/" in asset.name or asset.name.startswith("."):
        raise UpdateError("Nombre de archivo no válido en la release.")
    dest = Path(tempfile.mkdtemp(prefix="notification-checker-update-")) / asset.name
    req = urllib.request.Request(asset.url, headers={"User-Agent": USER_AGENT})
    sha = hashlib.sha256()
    done = 0
    try:
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or asset.size or 0)
            while chunk := resp.read(256 * 1024):
                done += len(chunk)
                if done > MAX_DOWNLOAD:
                    raise UpdateError("La descarga es demasiado grande.")
                sha.update(chunk)
                fh.write(chunk)
                if progress:
                    progress(done, total)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"No se pudo descargar la actualización ({exc}).") from None
    if asset.sha256 and sha.hexdigest() != asset.sha256.lower():
        dest.unlink(missing_ok=True)
        raise UpdateError("El archivo descargado no coincide con el publicado en GitHub "
                          "(suma SHA-256 distinta). No se ha instalado nada.")
    return dest


def _old_exe(target: Path) -> Path:
    return target.with_name(target.stem + ".old.exe")


def cleanup_old_exe() -> None:
    """Borra el `.exe` anterior que dejó la última actualización (al arrancar)."""
    if is_frozen_exe():
        try:
            _old_exe(Path(sys.executable)).unlink(missing_ok=True)
        except OSError:
            pass


def _replace_exe(path: Path) -> None:
    target = Path(sys.executable)
    old = _old_exe(target)
    try:
        old.unlink(missing_ok=True)
        target.rename(old)
    except OSError as exc:
        shutil.rmtree(path.parent, ignore_errors=True)
        raise UpdateError(f"No se puede reemplazar {target.name} en su carpeta ({exc}). "
                          "Mueve la app a una carpeta tuya, como Descargas o Documentos.") from None
    try:
        shutil.move(str(path), str(target))
    except OSError as exc:
        old.rename(target)  # deja la versión que había
        raise UpdateError(f"No se pudo colocar la versión nueva ({exc}).") from None
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)


def install(path: Path, method: str) -> None:
    if method == "exe":
        _replace_exe(path)
        return
    if method == "pacman":
        cmd = ["pkexec", "pacman", "-U", "--noconfirm", "--needed", str(path)]
    elif method == "pipx":
        cmd = ["pipx", "install", "--force", str(path)]
    elif method == "pip":
        cmd = [sys.executable, "-m", "pip", "install", "--upgrade", str(path)]
    else:
        raise UpdateError("Esta instalación no se puede actualizar automáticamente.")
    log.info("Instalando actualización: %s", " ".join(cmd[:3]))
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdateError(f"No se pudo ejecutar el instalador ({exc}).") from None
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)
    if method == "pacman" and res.returncode in (126, 127):
        raise UpdateError("Instalación cancelada: no se concedió el permiso de administrador.")
    if res.returncode != 0:
        tail = (res.stderr or res.stdout or "").strip().splitlines()[-4:]
        raise UpdateError("El instalador terminó con un error:\n" + "\n".join(tail))


def restart_command() -> list[str]:
    """Vuelve a abrir la app con el mismo intérprete (ya con el código nuevo)."""
    if is_frozen_exe():
        return [sys.executable]
    return [sys.executable, "-m", "notification_checker"]


__all__ = [
    "ApiError", "Asset", "Release", "UpdateError", "RELEASES_PAGE", "can_install",
    "check_for_update", "cleanup_old_exe", "clean_notes", "download", "install", "install_method", "is_newer",
    "pick_asset", "restart_command",
]
