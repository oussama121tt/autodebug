from pkg.sizes import to_bytes


def test_kib_is_1024_bytes():
    assert to_bytes(1) == 1024
