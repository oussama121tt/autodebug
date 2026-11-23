from themes.app import theme_name


def test_override_does_not_leak_into_defaults():
    assert theme_name({"theme": "dark"}) == "dark"
    assert theme_name({}) == "light"
