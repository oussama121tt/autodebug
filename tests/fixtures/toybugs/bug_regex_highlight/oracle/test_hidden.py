from snippets.search import snippet


def test_regex_metacharacters_are_literal():
    assert snippet("C++ et C", "C++") == "<mark>C++</mark> et C"
