"""Client HTTP minimal."""


def get(url, timeout=2.0, transport=None):
    """Renvoie le corps de la réponse ; chaîne vide si le serveur ne répond pas."""
    try:
        return transport(url, timeout)
    except ConnectionError:
        return ""
