"""Pages d'un rapport."""

from .window import span


def read_page(items, index, size):
    """Renvoie la page ``index`` (base 1)."""
    start, end = span(index, size, len(items))
    return items[start:end]


def last_page(items, size):
    """Renvoie la dernière page complète ou partielle."""
    index = -(-len(items) // size)
    return read_page(items, index, size)
