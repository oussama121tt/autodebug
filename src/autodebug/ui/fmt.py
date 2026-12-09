"""Formatage unique de l'interface : nombres, dates, chemins.

Une seule fonction par type de valeur, utilisée par tous les gabarits (filtres Jinja ``fr``,
``date``, ``path_short``, ``path_parts``), pour qu'un même type s'affiche partout de la même façon.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

DATE_FMT = "%d/%m/%Y %H:%M"  # 22/11/2026 01:03 : le seul format de date de l'interface
_SEP = re.compile(r"([\\/])")


def fr_number(value: Any, digits: int | None = None) -> str:
    """Nombre au format français : virgule décimale, espace fine insécable pour les milliers."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return "" if value is None else str(value)
    text = f"{value:,.{digits}f}" if digits is not None else f"{value:,}"
    return text.replace(",", "\u202f").replace(".", ",")


def to_datetime(value: Any) -> datetime | None:
    """datetime, ou chaîne ISO 8601 (avec ou sans fuseau, décimales quelconques) ; sinon None."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return dt.astimezone() if dt.tzinfo else dt  # heure locale


def fr_datetime(value: Any, *, seconds: bool = False, date: bool = True) -> str:
    """« 22/11/2026 01:03 ». ``seconds`` ajoute :ss ; ``date=False`` ne garde que l'heure."""
    dt = to_datetime(value)
    if dt is None:
        return ""
    fmt = ("%d/%m/%Y " if date else "") + ("%H:%M:%S" if seconds else "%H:%M")
    return dt.strftime(fmt)


def path_parts(path: Any) -> list[str]:
    """Chemin découpé en morceaux, chaque séparateur collé au morceau qui le précède.

    Le gabarit insère une possibilité de coupure (``<wbr>``) entre les morceaux : un chemin long
    ne se coupe qu'aux séparateurs, jamais au milieu d'un nom.
    """
    text = "" if path is None else str(path)
    pieces = _SEP.split(text)
    out: list[str] = []
    for piece in pieces:
        if _SEP.fullmatch(piece) and out:
            out[-1] += piece
        elif piece:
            out.append(piece)
    return out


def path_short(path: Any, max_len: int = 36) -> str:
    """Raccourci au milieu : « C:\\Users\\…\\autodebug\\data » (2 premiers, 2 derniers morceaux)."""
    text = "" if path is None else str(path)
    if len(text) <= max_len:
        return text
    sep = "\\" if text.count("\\") >= text.count("/") else "/"
    names = [p for p in re.split(r"[\\/]", text) if p]
    if len(names) <= 4:
        return text
    return sep.join([*names[:2], "…", *names[-2:]])
