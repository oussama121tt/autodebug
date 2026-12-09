from prices.cart import summary
from prices.display import format_price


def test_price_with_cents():
    assert format_price(12.5) == "12.50 €"


def test_summary():
    assert summary(10) == "Total : 10.00 €"
