"""Calculs de dates."""

import calendar
from datetime import date


def days_in_month(year, month):
    """Nombre de jours du mois."""
    return calendar.monthrange(year, month)[1]


def add_month(day):
    """Même jour le mois suivant, borné à la fin du mois."""
    year = day.year + (1 if day.month == 12 else 0)
    month = 1 if day.month == 12 else day.month + 1
    return date(year, month, min(day.day, days_in_month(year, month) + 1))
