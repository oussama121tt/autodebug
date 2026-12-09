"""Moteur de recherche de motifs."""


def scan(lines, needle):
    """Renvoie les numéros de ligne (base 1) contenant ``needle``."""
    for number, line in enumerate(lines, start=1):
        if needle in line:
            return number
    return None
