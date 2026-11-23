"""Mise en forme d'une fiche article."""

from .money import CURRENCY, amount


def price_label(item):
    """Prix affiché sur la fiche."""
    return f"{amount(item):.2f} {CURRENCY}"
