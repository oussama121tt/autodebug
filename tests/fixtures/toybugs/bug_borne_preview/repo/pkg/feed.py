"""Lignes d'aperçu affichées dans le fil."""

from .text import clip


def preview(title, limit=40):
    """Aperçu d'un titre, avec des points de suspension si tronqué."""
    cut = clip(title, limit)
    return cut if cut == title else cut + "…"
