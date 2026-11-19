"""Conversions de tailles."""

KIB = 1000


def to_bytes(size_kib):
    """Convertit une taille en kibioctets en octets."""
    return int(size_kib * KIB)


def human_readable(n_bytes):
    """Texte court pour une taille en octets."""
    return f"{n_bytes} o"
