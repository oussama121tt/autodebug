"""Liens exposés à l'interface."""

from .roles import may_edit


def edit_url(user, document):
    """URL d'édition, ou None si l'utilisateur n'a pas le droit."""
    return f"/docs/{document['id']}/edit" if may_edit(user, document) else None
