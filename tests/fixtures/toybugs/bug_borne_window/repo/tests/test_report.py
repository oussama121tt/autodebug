from batchkit.report import read_page


def test_first_page():
    assert read_page(list(range(10)), 1, 4) == [0, 1, 2, 3]


def test_middle_page():
    assert read_page(list(range(10)), 2, 4) == [4, 5, 6, 7]
