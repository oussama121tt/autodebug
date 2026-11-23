"""Lignes de facture."""

from .pricing import discounted


def invoice_line(label, price):
    """Ligne de facture avec le prix remisé."""
    return f"{label} : {discounted(price):.2f} €"
