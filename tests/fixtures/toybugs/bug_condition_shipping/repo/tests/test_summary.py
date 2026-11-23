from checkout.shipping import shipping_cost
from checkout.summary import total_with_shipping


def test_shipping_charged_below_threshold():
    assert shipping_cost(49.99) == 4.9


def test_total_includes_shipping():
    assert total_with_shipping(80) == 80
