"""Normalisation des fiches utilisateur."""


def normalize_name(user):
    """Renvoie le nom affiché : espaces retirés, initiale en majuscule."""
    name = user.get("name")
    return name.strip().title()


def display_label(user):
    return f"{normalize_name(user)} <{user.get('email', '')}>"
