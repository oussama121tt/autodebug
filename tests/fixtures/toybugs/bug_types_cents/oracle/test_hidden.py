from invoices.totals import total


def test_cents_are_kept():
    assert total(["0,35", "1,20"]) == 1.55
