from links.pages import detail_url


def test_existing_query_is_preserved():
    assert detail_url("https://x.test/page/3?ref=mail") == "https://x.test/page/3?ref=mail&tab=info"
