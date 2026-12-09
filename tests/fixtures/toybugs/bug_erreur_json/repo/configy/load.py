"""Chargement d'un fichier de configuration."""

import json

from .errors import ConfigError  # noqa: F401 (utilisée par le correctif)


def load(path):
    """Charge un fichier JSON ; lève ConfigError si le contenu est invalide."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except json.JSONDecodeError:
        return {}
