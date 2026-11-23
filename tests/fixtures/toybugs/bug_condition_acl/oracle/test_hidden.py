from accounts.api import edit_url


def test_locked_document_not_editable():
    assert edit_url({"role": "owner"}, {"id": 3, "locked": True}) is None


def test_unlocked_document_still_editable():
    assert edit_url({"role": "owner"}, {"id": 3, "locked": False}) == "/docs/3/edit"
