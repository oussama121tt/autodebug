"""Chemins et réglages. Tous les chemins passent par pathlib ; aucun chemin machine en dur.

Les données lourdes (modèles, binaires, clones, caches, cas synthétiques) vont dans
AUTODEBUG_DATA_DIR, réglée dans .env.local, pour rester hors de OneDrive. Sans ce réglage,
DATA_DIR = <dépôt>/data.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parents[1]
ENV_LOCAL = REPO_ROOT / ".env.local"


def load_env_local(path: Path = ENV_LOCAL) -> None:
    """Lit KEY=VALEUR de .env.local dans os.environ. Une variable déjà définie n'est pas écrasée."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_local()

_DATA_ENV = os.environ.get("AUTODEBUG_DATA_DIR", "").strip()
DATA_DIR = Path(_DATA_ENV) if _DATA_ENV else REPO_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"


def index_cache_dir() -> Path:
    """Cache d'index partagé ; clé = SHA-256 du contenu du fichier, sans collision entre dépôts."""
    return CACHE_DIR / "index"
