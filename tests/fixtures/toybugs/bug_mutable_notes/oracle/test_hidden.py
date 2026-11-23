from notes.digest import add_to_digest


def test_digest_is_independent_between_calls():
    assert add_to_digest("x") == ["x"]
    assert add_to_digest("y") == ["y"]
