"""Somme des lignes de facture."""

from .parsing import as_amount


def total(lines):
    """Somme des montants saisis."""
    return round(sum(as_amount(line) for line in lines), 2)
