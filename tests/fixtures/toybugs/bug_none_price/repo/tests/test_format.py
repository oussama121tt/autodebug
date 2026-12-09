from shop.format import price_label
from shop.money import amount


def test_amount_reads_price():
    assert amount({"price": 12.5}) == 12.5


def test_price_label_two_decimals():
    assert price_label({"price": 12.5}) == "12.50 €"
