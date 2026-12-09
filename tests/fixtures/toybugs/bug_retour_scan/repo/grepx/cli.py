"""Affichage des résultats."""

from .engine import scan


def report(lines, needle):
    """Liste des numéros trouvés, séparés par des virgules."""
    hit = scan(lines, needle)
    return "" if hit is None else str(hit)
