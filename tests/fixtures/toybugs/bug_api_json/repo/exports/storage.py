"""Écriture de fichiers JSON."""

import json


def write_json(path, payload):
    """Écrit ``payload`` en JSON UTF-8."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(str(payload)))
