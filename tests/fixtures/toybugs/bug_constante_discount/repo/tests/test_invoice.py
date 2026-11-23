from billing.invoice import invoice_line
from billing.pricing import DISCOUNT_RATE


def test_announced_rate():
    assert DISCOUNT_RATE == 0.20


def test_free_item_line():
    assert invoice_line("Offert", 0) == "Offert : 0.00 €"
