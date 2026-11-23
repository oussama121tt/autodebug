"""Récupération des offres d'emploi."""

from .client import get


def fetch_feed(transport):
    """Flux brut, chaîne vide si le serveur ne répond pas."""
    return get("https://example.invalid/feed", transport=transport)
