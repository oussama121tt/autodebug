from jobs.fetch import fetch_feed


def test_timeout_is_handled():
    def slow(url, timeout):
        raise TimeoutError("timed out")

    assert fetch_feed(slow) == ""
