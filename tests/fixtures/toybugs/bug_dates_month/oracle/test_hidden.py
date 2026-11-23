from datetime import date

from billingcycle.period import next_cycle


def test_month_end_is_clamped():
    assert next_cycle(date(2024, 1, 31)) == date(2024, 2, 29)
    assert next_cycle(date(2024, 3, 31)) == date(2024, 4, 30)
