from invoices.parsing import as_amount
from invoices.totals import total


def test_whole_euros():
    assert as_amount("12") == 12


def test_total_whole_euros():
    assert total(["1", "2"]) == 3
