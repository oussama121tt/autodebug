from themes.app import theme_name
from themes.overrides import merged


def test_override_is_applied():
    assert merged({"lang": "en"})["lang"] == "en"


def test_default_theme_without_override():
    assert theme_name({}) == "light"
