from profiles.names import initials
from profiles.view import avatar_alt


def test_initials_of_full_name():
    assert initials("ada lovelace") == "A"


def test_avatar_alt_with_name():
    assert avatar_alt({"name": "Ada"}) == "Avatar de A"
