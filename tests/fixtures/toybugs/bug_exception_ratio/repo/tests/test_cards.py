from statsdash.cards import success_rate
from statsdash.rates import ratio


def test_ratio():
    assert ratio(1, 4) == 0.25


def test_success_rate():
    assert success_rate(3, 4) == 75
