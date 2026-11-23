"""Résumé de commande."""

from .shipping import shipping_cost


def total_with_shipping(total):
    """Total à payer, frais de port compris."""
    return total + shipping_cost(total)
