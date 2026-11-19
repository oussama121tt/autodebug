from pkg.sizes import human_readable


def test_human_readable_bytes():
    assert human_readable(512) == "512 o"
