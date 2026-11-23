from notes.digest import add_to_digest
from notes.store import append_note


def test_explicit_list_receives_note():
    assert append_note("a", []) == ["a"]


def test_digest_returns_list():
    assert add_to_digest("x") == ["x"]
