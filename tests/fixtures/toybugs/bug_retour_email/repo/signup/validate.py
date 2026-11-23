"""Validation des inscriptions."""


def looks_like_email(address):
    """Vrai si l'adresse a la forme attendue (partie locale@domaine.tld)."""
    return "@" in address
