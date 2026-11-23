from links.pages import detail_url
from links.urls import with_query


def test_with_query_on_plain_url():
    assert with_query("https://x.test/a", {"b": "1"}) == "https://x.test/a?b=1"


def test_detail_url():
    assert detail_url("https://x.test/items/3") == "https://x.test/items/3?tab=info"
