"""Calcul des fenêtres de lecture paginée."""


def span(index, size, total):
    """Bornes [début, fin) de la fenêtre ``index`` (base 1)."""
    start = (index - 1) * size
    return start, min(start + size, total - 1)
