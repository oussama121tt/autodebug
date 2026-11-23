"""Traitement du formulaire d'inscription."""

from .validate import looks_like_email


def accept(email):
    """Message affiché après soumission."""
    return "Inscription reçue" if looks_like_email(email) else "Adresse invalide"
