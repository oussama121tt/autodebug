from pkg.users import display_label


def test_display_label_with_name():
    assert display_label({"name": " ada lovelace ", "email": "a@x"}) == "Ada Lovelace <a@x>"
