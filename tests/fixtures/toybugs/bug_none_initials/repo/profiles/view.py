"""Petits textes de la fiche profil."""

from .names import initials


def avatar_alt(profile):
    """Texte alternatif de l'avatar."""
    return f"Avatar de {initials(profile.get('name', ''))}"
