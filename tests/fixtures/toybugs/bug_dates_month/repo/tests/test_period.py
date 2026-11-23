from datetime import date

from billingcycle.period import next_cycle
from billingcycle.utils import add_month, days_in_month


def test_days_in_month_leap_year():
    assert days_in_month(2024, 2) == 29


def test_add_month_mid_month():
    assert add_month(date(2024, 1, 15)) == date(2024, 2, 15)


def test_next_cycle_mid_month():
    assert next_cycle(date(2024, 1, 15)) == date(2024, 2, 15)
