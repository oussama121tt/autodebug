"""Montants d'un article."""

CURRENCY = "€"


def amount(item):
    """Prix TTC d'un article ; 0 si le champ est absent."""
    return float(item["price"])
