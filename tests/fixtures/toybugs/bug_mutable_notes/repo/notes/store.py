"""Petit carnet de notes en mémoire."""


def append_note(text, notes=[]):  # noqa: B006
    """Ajoute une note et renvoie le carnet."""
    notes.append(text)
    return notes
