"""Extraits de résultats."""

from .markup import emphasize


def snippet(text, term):
    """Extrait avec le terme mis en évidence."""
    return emphasize(text, term)
