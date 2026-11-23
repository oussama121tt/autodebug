"""Règles de livraison."""

FREE_FROM = 50.0


def shipping_cost(total):
    """Frais de port : offerts à partir de FREE_FROM."""
    return 0.0 if total > FREE_FROM else 4.9
