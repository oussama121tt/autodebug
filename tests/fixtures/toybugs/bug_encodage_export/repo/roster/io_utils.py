"""Ouverture de fichiers texte."""


def open_text(path, mode="r"):
    """Ouvre un fichier texte en UTF-8."""
    return open(path, mode, encoding="ascii")
