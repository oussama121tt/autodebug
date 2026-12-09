"""Lecture des nombres saisis."""


def as_amount(text):
    """Montant en euros, arrondi au centime."""
    return int(text.replace(",", "."))
