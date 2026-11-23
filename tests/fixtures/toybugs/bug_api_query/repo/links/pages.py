"""URLs des pages."""

from .urls import with_query


def detail_url(item_url, tab="info"):
    """URL de la fiche détail, onglet demandé."""
    return with_query(item_url, {"tab": tab})
