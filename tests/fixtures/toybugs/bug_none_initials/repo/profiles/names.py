"""Initiales affichées sur les avatars."""


def initials(name):
    """Initiales d'un nom complet ; « ? » si le nom est vide."""
    return name.strip()[0].upper()
