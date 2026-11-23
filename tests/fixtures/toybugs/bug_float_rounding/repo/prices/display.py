"""Affichage des prix."""


def format_price(amount):
    """Prix en euros avec deux décimales."""
    return f"{int(amount * 100) / 100:.2f} €"
