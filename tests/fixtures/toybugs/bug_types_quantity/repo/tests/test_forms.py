import pytest
from cart.forms import quantity


def test_negative_quantity_rejected():
    with pytest.raises(ValueError):
        quantity("-2")
