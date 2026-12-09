from pkg.feed import preview


def test_preview_never_exceeds_limit():
    assert preview("abcdefghij", 5) == "abcde…"
