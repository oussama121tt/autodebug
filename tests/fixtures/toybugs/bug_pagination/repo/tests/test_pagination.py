from pkg.pagination import page_count


def test_page_count_exact():
    assert page_count(10, 5) == 2


def test_page_count_partial():
    assert page_count(11, 5) == 3
