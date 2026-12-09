"""Export de la liste des inscrits."""

from .io_utils import open_text


def export_names(path, names):
    """Écrit un nom par ligne."""
    with open_text(path, "w") as handle:
        handle.write("\n".join(names) + "\n")
