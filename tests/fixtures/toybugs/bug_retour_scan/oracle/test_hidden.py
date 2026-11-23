from grepx.cli import report


def test_all_occurrences_reported():
    assert report(["a", "b hit", "hit"], "hit") == "2,3"
