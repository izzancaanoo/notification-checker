"""Formato de números y fechas en español."""

from datetime import datetime

from ..models import now_utc


def fmt_num(value: int | None) -> str:
    if value is None:
        return "—"
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.1f} M".replace(".", ",")
    if abs(value) >= 10_000:
        return f"{value / 1_000:.1f} K".replace(".", ",")
    return f"{value:,}".replace(",", ".")


def fmt_relative(dt: datetime) -> str:
    seconds = (now_utc() - dt).total_seconds()
    if seconds < 60:
        return "ahora"
    if seconds < 3600:
        return f"hace {int(seconds // 60)} min"
    if seconds < 86400:
        return f"hace {int(seconds // 3600)} h"
    days = int(seconds // 86400)
    if days == 1:
        return "ayer"
    if days < 7:
        return f"hace {days} días"
    return dt.astimezone().strftime("%d/%m/%Y")


def day_group(dt: datetime) -> str:
    today = datetime.now().date()
    d = dt.astimezone().date()
    delta = (today - d).days
    if delta <= 0:
        return "HOY"
    if delta == 1:
        return "AYER"
    if delta < 7:
        return "ESTA SEMANA"
    return "ANTERIORES"


def greeting_for_hour(hour: int | None = None) -> str:
    hour = datetime.now().hour if hour is None else hour
    if 6 <= hour < 13:
        return "Buenos días"
    if 13 <= hour < 21:
        return "Buenas tardes"
    return "Buenas noches"
