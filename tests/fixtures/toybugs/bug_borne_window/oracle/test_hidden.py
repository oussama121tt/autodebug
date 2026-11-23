from batchkit.report import last_page


def test_last_partial_page_keeps_last_item():
    assert last_page(list(range(10)), 4) == [8, 9]
