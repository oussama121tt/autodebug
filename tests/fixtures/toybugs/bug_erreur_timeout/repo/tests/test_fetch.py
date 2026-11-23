from jobs.client import get
from jobs.fetch import fetch_feed


def transport_ok(url, timeout):
    return '{"jobs": []}'


def test_get_returns_body():
    assert get("https://example.invalid", transport=transport_ok) == '{"jobs": []}'


def test_fetch_feed_connection_error():
    def down(url, timeout):
        raise ConnectionError("refusé")

    assert fetch_feed(down) == ""
