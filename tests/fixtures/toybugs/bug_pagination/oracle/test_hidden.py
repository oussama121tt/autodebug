from pkg.pagination import paginate


def test_last_item_of_page_is_kept():
    assert paginate(list(range(10)), 5, 1) == [0, 1, 2, 3, 4]
