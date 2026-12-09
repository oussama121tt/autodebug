"""Remises commerciales."""

DISCOUNT_RATE = 0.20


def discounted(price):
    """Prix après remise."""
    return round(price * 0.1, 2)
