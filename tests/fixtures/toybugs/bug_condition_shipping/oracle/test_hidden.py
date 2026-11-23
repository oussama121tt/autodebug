from checkout.summary import total_with_shipping


def test_free_shipping_at_threshold():
    assert total_with_shipping(50.0) == 50.0
