"""Cartes du tableau de bord."""

from .rates import ratio


def success_rate(successes, attempts):
    """Taux affiché en pourcentage arrondi."""
    return round(ratio(successes, attempts) * 100)
