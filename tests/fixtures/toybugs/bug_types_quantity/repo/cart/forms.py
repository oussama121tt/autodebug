"""Lecture des champs du panier."""


def quantity(raw):
    """Quantité entière saisie par l'utilisateur."""
    value = raw.strip()
    if value.startswith("-"):
        raise ValueError("quantité négative")
    return value
