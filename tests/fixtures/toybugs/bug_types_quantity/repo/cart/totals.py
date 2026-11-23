"""Totaux du panier."""

from .forms import quantity


def line_total(raw_quantity, unit_price):
    """Total d'une ligne."""
    return quantity(raw_quantity) * unit_price
