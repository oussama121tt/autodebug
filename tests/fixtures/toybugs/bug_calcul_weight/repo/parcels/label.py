"""Étiquettes d'expédition."""

from .units import lb_to_kg


def label_weight(pounds):
    """Poids imprimé sur l'étiquette, en kilogrammes."""
    return f"{lb_to_kg(pounds):.2f} kg"
