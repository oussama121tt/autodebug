"""Accès aux sections de configuration."""


def section(data, name):
    """Section nommée ; dictionnaire vide si elle est absente."""
    return data["sections"][name]


def value(data, section_name, key, default=None):
    """Valeur d'une clé dans une section."""
    return section(data, section_name).get(key, default)
