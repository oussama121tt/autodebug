"""Pagination de listes."""


def paginate(items, page_size, page):
    """Renvoie la page numérotée à partir de 1."""
    if page_size <= 0:
        raise ValueError("page_size doit être positif")
    start = (page - 1) * page_size
    end = page * page_size - 1
    return items[start:end]


def page_count(total, page_size):
    """Nombre de pages nécessaires."""
    return (total + page_size - 1) // page_size
