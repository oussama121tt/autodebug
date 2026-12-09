from pkg.feed import preview


def test_short_title_unchanged():
    assert preview("Court", 10) == "Court"


def test_exact_length_unchanged():
    assert preview("DouzeCaract", 11) == "DouzeCaract"
