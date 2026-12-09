from profiles.view import avatar_alt


def test_blank_name_uses_fallback():
    assert avatar_alt({"name": "   "}) == "Avatar de ?"
    assert avatar_alt({}) == "Avatar de ?"
