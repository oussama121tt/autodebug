from shop.format import price_label


def test_missing_price_is_zero():
    assert price_label({"name": "Lampe"}) == "0.00 €"
    assert price_label({"name": "Lampe", "price": None}) == "0.00 €"
