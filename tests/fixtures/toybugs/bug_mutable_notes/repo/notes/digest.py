"""Résumé du carnet."""

from .store import append_note


def add_to_digest(text):
    """Ajoute une note au carnet par défaut."""
    return append_note(text)
