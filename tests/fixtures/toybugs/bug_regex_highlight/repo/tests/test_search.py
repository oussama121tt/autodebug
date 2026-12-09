from snippets.markup import emphasize
from snippets.search import snippet


def test_plain_term_highlighted():
    assert emphasize("hello", "ell") == "h<mark>ell</mark>o"


def test_snippet_plain_term():
    assert snippet("un mot ici", "mot") == "un <mark>mot</mark> ici"
