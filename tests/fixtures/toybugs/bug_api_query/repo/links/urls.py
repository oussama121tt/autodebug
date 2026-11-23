"""Construction d'URL."""


def with_query(url, params):
    """Ajoute des paramètres à une URL."""
    query = "&".join(f"{key}={value}" for key, value in params.items())
    return f"{url}?{query}"
