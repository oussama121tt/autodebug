from billing.invoice import invoice_line


def test_twenty_percent_discount():
    assert invoice_line("Lampe", 200) == "Lampe : 160.00 €"
