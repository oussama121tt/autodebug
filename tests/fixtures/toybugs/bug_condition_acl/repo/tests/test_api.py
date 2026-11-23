from accounts.api import edit_url


def test_owner_can_edit_unlocked():
    assert edit_url({"role": "owner"}, {"id": 3}) == "/docs/3/edit"


def test_reader_cannot_edit():
    assert edit_url({"role": "reader"}, {"id": 3}) is None
