"""Export des utilisateurs."""

from .storage import write_json


def export_users(path, users):
    """Exporte la liste des utilisateurs."""
    write_json(path, {"users": users, "count": len(users)})
