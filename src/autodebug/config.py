"""Chemins et réglages. Tous les chemins passent par pathlib ; aucun chemin machine en dur."""

from __future__ import annotations

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parents[1]
DATA_DIR = REPO_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"


def index_cache_dir() -> Path:
    """Cache d'index partagé ; clé = SHA-256 du contenu du fichier, sans collision entre dépôts."""
    return CACHE_DIR / "index"
