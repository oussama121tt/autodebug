from pkg.users import display_label


def test_missing_name_does_not_crash():
    assert display_label({"email": "b@x"}) == " <b@x>"
