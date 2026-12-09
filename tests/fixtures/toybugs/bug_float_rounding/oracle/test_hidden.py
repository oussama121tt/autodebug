from prices.cart import summary


def test_price_029_not_truncated():
    assert summary(0.29) == "Total : 0.29 €"
