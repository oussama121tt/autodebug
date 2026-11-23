"""Application des réglages utilisateur."""

from .defaults import DEFAULTS


def merged(overrides):
    """Réglages effectifs : défauts écrasés par les choix utilisateur."""
    config = DEFAULTS
    config.update(overrides)
    return config
