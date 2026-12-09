"""Bornes des cycles de facturation."""

from .utils import add_month


def next_cycle(start):
    """Début du cycle suivant."""
    return add_month(start)
