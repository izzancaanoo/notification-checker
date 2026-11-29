"""Convierte cada notificación en un texto claro, con el mismo formato para todas las redes.

En lugar de mostrar la frase tal cual la escribe Facebook o Instagram («A Ana le gusta tu
comentario: "…" 2 h·Una reacción»), se separa en:

- un titular que dice qué ha pasado («"Me gusta" en tu comentario»),
- quién lo hizo y dónde («Ana · en «Grupo de cuidadores»»),
- y el texto citado (el comentario o el mensaje), si lo hay.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..facebook_web import _highlight
from ..models import Notification


@dataclass
class Description:
    headline: str
    who: str = ""     # personas o cuenta que lo hicieron
    where: str = ""   # grupo o página donde ocurrió
    quote: str = ""   # texto del comentario, mensaje o aviso
    quoted: bool = False  # True si `quote` lo escribió otra persona (se muestra entre comillas)


# Objeto de la notificación según la frase original (lo más específico primero).
_OBJECTS = (
    ("tu respuesta a una pregunta", "tu respuesta a una pregunta"),
    ("tu comentario de una foto", "tu comentario en una foto"),
    ("tu comentario de una publicación", "tu comentario en una publicación"),
    ("tu comentario de un vídeo", "tu comentario en un vídeo"),
    ("tu comentario", "tu comentario"),
    ("tu respuesta", "tu respuesta"),
    ("una foto que estás siguiendo", "una foto que sigues"),
    ("una publicación que estás siguiendo", "una publicación que sigues"),
    ("un vídeo que estás siguiendo", "un vídeo que sigues"),
    ("tu publicación", "tu publicación"),
    ("tu foto", "tu foto"),
    ("tu vídeo", "tu vídeo"),
    ("tu video", "tu vídeo"),
    ("tu reel", "tu reel"),
    ("tu historia", "tu historia"),
    ("sus comentarios", "sus comentarios"),
    ("un comentario", "un comentario"),
    ("una foto", "una foto"),
    ("una publicación", "una publicación"),
    ("un vídeo", "un vídeo"),
)

# Restos de la interfaz de Facebook al final de la frase: «2 h·Una reacción», «11 h·2 reacciones».
_TRAILER = re.compile(r"\s*\d+\s*(?:min|h|d|sem|a)\w*\s*·.*$", re.I)
_QUOTE = re.compile(r"[:]\s*[\"“«](.+?)[\"”»](?=\s|$|\.)", re.S)
_LIKE_ACTOR = re.compile(r"^A\s+(.+?)\s+(?:le|les)\s+gusta", re.I)
_PLURAL = re.compile(r"\s(?:y|e)\s|personas más|,", re.I)


def _object(text: str, default: str) -> str:
    low = text.lower()
    for needle, nice in _OBJECTS:
        if needle in low:
            return nice
    return default


def _plural(who: str) -> bool:
    return bool(_PLURAL.search(who or ""))


def _clean_sentence(text: str) -> tuple[str, str]:
    """(frase sin restos de interfaz, texto citado)."""
    quote = ""
    m = _QUOTE.search(text)
    if m:
        quote = m.group(1).strip()
        text = text[:m.start()].strip()
    text = _TRAILER.sub("", text).strip()
    return text, quote


def _describe_facebook_web(n: Notification) -> Description:
    sentence, quote = _clean_sentence(n.title)
    low = sentence.lower()
    who = n.actor
    m = _LIKE_ACTOR.match(sentence)
    if m:
        who = m.group(1)
    place = _highlight(sentence) or n.highlight.split(': "')[0].strip()
    where = f"en «{place}»" if place else ""
    many = _plural(who)

    if n.kind == "comment":
        obj = _object(low, "una publicación")
        head = f"{'Nuevos comentarios' if many else 'Nuevo comentario'} en {obj}"
    elif n.kind == "reply":
        obj = _object(low, "tu comentario")
        head = f"{'Nuevas respuestas' if many else 'Nueva respuesta'} a {obj}"
    elif n.kind == "like":
        obj = _object(low, "tu publicación")
        if "gusta" in low:
            head = f"«Me gusta» en {obj}"
        else:
            head = f"{'Reacciones' if many else 'Nueva reacción'} a {obj}"
    elif n.kind == "mention":
        if "etiquet" in low or "tagged" in low:
            head = f"Te han etiquetado en {_object(low, 'una publicación')}"
        else:
            head = f"Te han mencionado en {_object(low, 'un comentario')}"
    elif n.kind == "share":
        head = f"Han compartido {_object(low, 'tu publicación')}"
    elif n.kind == "friend":
        head = "Amistades y seguidores"
        return Description(head, quote=sentence)
    elif n.kind == "event":
        head = "Eventos y cumpleaños"
        return Description(head, quote=sentence)
    elif n.kind == "group":
        head = "Novedad en un grupo"
        return Description(head, quote=sentence)
    else:
        security = "inicio de sesión" in low or "contraseña" in low or "seguridad" in low
        head = "Aviso de seguridad de Facebook" if security else "Aviso de Facebook"
        return Description(head, quote=sentence)
    return Description(head, who=who, where=where, quote=quote, quoted=bool(quote))


def describe(n: Notification) -> Description:
    if n.id.startswith("fbw:"):
        return _describe_facebook_web(n)

    title, body, who = n.title, (n.body or "").strip(), n.actor
    low = title.lower()
    page = n.network == "facebook"
    if n.kind == "comment" and who:
        return Description("Nuevo comentario en tu publicación", who=who, quote=body, quoted=True)
    if n.kind == "reply":
        return Description("Nueva respuesta en los comentarios de tu publicación", who=who,
                           quote=body, quoted=True)
    if n.kind == "message":
        head = "Nuevo mensaje en tu Página" if page else "Nuevo mensaje directo"
        return Description(head, who=who, quote=body, quoted=body != "(archivo adjunto)")
    if n.kind == "own_message":
        head = "Conversación de tu Página" if page else "Conversación de mensajes directos"
        return Description(head, who=title.replace("Le escribiste a ", ""),
                           quote=f"Tú: {body}" if body else "")
    if n.kind == "mention":
        head = "Te han etiquetado en una publicación" if "etiquet" in low else "Te han mencionado"
        return Description(head, who=who, quote=body, quoted=True)
    if n.kind == "own_comment":
        head = "Respondiste a un comentario" if "respondiste" in low else "Comentaste en tu publicación"
        return Description(head, quote=body, quoted=True)
    if n.kind == "follower":
        body = re.sub(r"^Ahora tienes 1 seguidores\.$", "Ahora tienes 1 seguidor.", body)
    # Resúmenes que genera la propia app («+3 me gusta en tu publicación», «2 seguidores nuevos»):
    # ya son claros; el cuerpo es la publicación o el total.
    return Description(title, who=who, quote=body)
