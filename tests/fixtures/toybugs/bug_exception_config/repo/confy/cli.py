"""Petite commande d'inspection de configuration."""

from .loader import value


def show(data):
    """Texte affiché par la commande ``show``."""
    timeout = value(data, "network", "timeout", 30)
    return f"timeout={timeout}"
