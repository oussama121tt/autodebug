"""Thème courant de l'application."""

from .defaults import DEFAULTS
from .overrides import merged


def theme_name(overrides):
    """Nom du thème à appliquer."""
    return merged(overrides).get("theme", DEFAULTS["theme"])
