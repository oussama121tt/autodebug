from confy.cli import show


def test_missing_section_uses_default():
    assert show({"sections": {}}) == "timeout=30"
    assert show({}) == "timeout=30"
