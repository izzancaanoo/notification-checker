"""Modelos de datos compartidos entre proveedores y la interfaz."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone

NETWORKS = ("instagram", "facebook", "tiktok")

# Al subirlo, cada red vuelve a hacer una sincronización completa del historial.
SYNC_VERSION = 2


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso(value: str | None) -> datetime:
    """Convierte fechas ISO (incluido el formato de Meta, +0000) a datetime con zona."""
    if not value:
        return now_utc()
    for fmt in ("%Y-%m-%dT%H:%M:%S%z",):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return now_utc()
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _from_dict(cls, data: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in names})


@dataclass
class Profile:
    network: str
    id: str
    name: str
    username: str = ""
    avatar_url: str = ""
    followers: int | None = None
    posts: int | None = None
    url: str = ""

    @property
    def display_name(self) -> str:
        return self.name or self.username

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Profile":
        return _from_dict(cls, data)


@dataclass
class DailyStat:
    """Visitas (o métrica equivalente) de las últimas 24 h."""

    network: str
    value: int | None
    label: str
    approximate: bool = False
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DailyStat":
        return _from_dict(cls, data)


@dataclass
class Notification:
    id: str
    network: str
    kind: str  # comment | reply | message | mention | follower | friend | like | share | event | group | activity | own_*
    title: str
    body: str
    timestamp: datetime
    url: str = ""
    actor: str = ""       # quién lo hizo (se muestra en negrita)
    image_url: str = ""   # foto de esa persona, si la hay
    highlight: str = ""   # segundo fragmento en negrita (p. ej. el nombre del grupo)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Notification":
        data = dict(data)
        data["timestamp"] = parse_iso(data.get("timestamp"))
        # La 1.0.0 guardaba las respuestas de otras personas como «comment».
        if data.get("kind") == "comment" and "respondió a un comentario" in (data.get("title") or ""):
            data["kind"] = "reply"
        return _from_dict(cls, data)


@dataclass
class RefreshResult:
    network: str
    profile: Profile
    stat: DailyStat
    notifications: list[Notification]
    avatar: bytes | None = None
    # Estado propio del proveedor que la ventana principal persiste (hilo principal).
    state_update: dict = field(default_factory=dict)
