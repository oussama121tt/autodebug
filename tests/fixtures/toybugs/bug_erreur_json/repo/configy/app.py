"""Démarrage de l'application."""

from .load import load


def start(path):
    """Message de démarrage."""
    settings = load(path)
    return f"port={settings.get('port', 8000)}"
