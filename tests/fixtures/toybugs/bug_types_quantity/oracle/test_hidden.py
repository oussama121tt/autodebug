from cart.forms import quantity
from cart.totals import line_total


def test_quantity_is_integer():
    assert quantity("3") == 3


def test_line_total_multiplies():
    assert line_total("3", 2.50) == 7.5
