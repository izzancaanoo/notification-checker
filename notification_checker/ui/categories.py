"""Categorías en las que se clasifican las notificaciones.

Cada notificación tiene un `kind` (lo pone el proveedor); varias clases se agrupan en una
misma categoría para que la lista sea fácil de recorrer.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import Notification


@dataclass(frozen=True)
class Category:
    key: str
    name: str
    short: str      # nombre corto para chips y tarjetas
    color: str
    icon: str
    kinds: tuple[str, ...]
    hint: str = ""  # qué incluye, para el tooltip
    unit: tuple[str, str] = ("aviso", "avisos")  # singular y plural para recuentos

    def count_text(self, n: int) -> str:
        return f"{n} {self.unit[0] if n == 1 else self.unit[1]}"


CATEGORIES: tuple[Category, ...] = (
    Category("messages", "Mensajes directos", "Mensajes", "#8b5cf6", "mail",
             ("message", "own_message"),
             "Mensajes directos de Instagram y mensajes de tu Página de Facebook.",
             unit=("mensaje", "mensajes")),
    Category("comments", "Comentarios en tus publicaciones", "Comentarios", "#22c55e", "comment",
             ("comment",),
             "Comentarios nuevos en tus publicaciones y vídeos.",
             unit=("comentario", "comentarios")),
    Category("replies", "Respuestas a comentarios", "Respuestas", "#14b8a6", "reply",
             ("reply",),
             "Respuestas en los hilos de comentarios de tus publicaciones.",
             unit=("respuesta", "respuestas")),
    Category("mentions", "Menciones y etiquetas", "Menciones", "#3b82f6", "at",
             ("mention",),
             "Cuando te mencionan o te etiquetan en una publicación.",
             unit=("mención", "menciones")),
    Category("reactions", "Me gusta y reacciones", "Me gusta", "#ec4899", "heart",
             ("like",),
             "«Me gusta» y reacciones en tus publicaciones y comentarios.",
             unit=("reacción", "reacciones")),
    Category("followers", "Seguidores y amistades", "Seguidores", "#f59e0b", "userplus",
             ("follower", "friend"),
             "Seguidores nuevos, solicitudes de amistad y amistades aceptadas.",
             unit=("seguidor", "seguidores")),
    Category("shares", "Compartidos", "Compartidos", "#f97316", "share",
             ("share",),
             "Cuando alguien comparte tu contenido.",
             unit=("compartido", "compartidos")),
    Category("groups", "Grupos", "Grupos", "#06b6d4", "accounts",
             ("group",),
             "Actividad en los grupos de Facebook de los que formas parte.",
             unit=("aviso de grupos", "avisos de grupos")),
    Category("events", "Eventos y cumpleaños", "Eventos", "#eab308", "calendar",
             ("event",),
             "Eventos, invitaciones y cumpleaños.",
             unit=("evento", "eventos")),
    Category("own", "Tu actividad", "Tu actividad", "#64748b", "check",
             ("own_comment",),
             "Comentarios y respuestas que has escrito tú.",
             unit=("comentario tuyo", "comentarios tuyos")),
    Category("other", "Otras notificaciones", "Otras", "#64748b", "bell",
             ("activity",),
             "Todo lo que no encaja en las categorías anteriores.",
             unit=("aviso", "avisos")),
)

BY_KEY = {c.key: c for c in CATEGORIES}
_BY_KIND = {k: c.key for c in CATEGORIES for k in c.kinds}


def category_of(n: Notification) -> str:
    return _BY_KIND.get(n.kind, "other")


def group_by_category(items: list[Notification]) -> dict[str, list[Notification]]:
    """Agrupa conservando el orden de entrada y el de `CATEGORIES`."""
    out: dict[str, list[Notification]] = {c.key: [] for c in CATEGORIES}
    for n in items:
        out[category_of(n)].append(n)
    return out
