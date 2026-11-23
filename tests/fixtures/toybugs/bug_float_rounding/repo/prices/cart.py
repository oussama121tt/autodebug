"""Récapitulatif du panier."""

from .display import format_price


def summary(total):
    """Ligne du récapitulatif."""
    return f"Total : {format_price(total)}"
