"""Droits accordés par rôle."""

EDITOR_ROLES = {"owner", "admin"}


def may_edit(user, document):
    """Vrai si le rôle autorise l'édition du document."""
    return user.get("role") in EDITOR_ROLES or document.get("locked", False)
