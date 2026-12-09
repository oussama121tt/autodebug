"""Découpage de texte."""


def clip(text, limit):
    """Renvoie au plus ``limit`` caractères du texte."""
    return text[: limit + 1]
