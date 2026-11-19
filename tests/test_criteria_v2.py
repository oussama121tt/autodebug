from __future__ import annotations

from eval.toybugs_eval import keyword_hits

from autodebug.pipeline import classify_repro_v2

ASSERT_OUT = (
    "tests/test_r.py:5: in test_x\n    assert f(1) == 2\n"
    "E   assert 1000 == 1024\nFAILED tests/test_r.py::test_x - assert 1000 == 1024"
)
CODE_EXC_OUT = (
    "tests/test_r.py:5: in test_x\n    display_label({})\n"
    "pkg/users.py:7: in normalize_name\n    return name.strip()\n"
    "E   AttributeError: 'NoneType' object has no attribute 'strip'"
)
TEST_IMPORT_OUT = (
    "E   ModuleNotFoundError: No module named 'pkg.nope'\n"
    "FAILED tests/test_r.py - ModuleNotFoundError"
)
TEST_OWN_EXC_OUT = (
    "tests/test_r.py:3: in test_x\n    x = None.foo\n"
    "E   AttributeError: 'NoneType' object has no attribute 'foo'"
)


def test_v2_accepts_assertion() -> None:
    assert classify_repro_v2(ASSERT_OUT, 1, [("tests/test_r.py", 5)])[0]


def test_v2_accepts_exception_raised_in_non_test_code() -> None:
    frames = [("tests/test_r.py", 5), ("pkg/users.py", 7)]
    assert classify_repro_v2(CODE_EXC_OUT, 1, frames)[0]


def test_v2_rejects_import_error_from_test() -> None:
    assert not classify_repro_v2(TEST_IMPORT_OUT, 1, [])[0]


def test_v2_rejects_exception_raised_by_the_test_itself() -> None:
    assert not classify_repro_v2(TEST_OWN_EXC_OUT, 1, [("tests/test_r.py", 3)])[0]


def test_v2_rejects_passing_test() -> None:
    assert not classify_repro_v2("1 passed", 0, [])[0]


def test_keyword_hits_whole_words_and_min_length() -> None:
    assert keyword_hits("la définie fin", ["fin"]) == []  # mot court, sous-chaîne refusée
    assert keyword_hits("une borne exclusive", ["borne", "exclusif"]) == ["borne"]
    assert keyword_hits("valeur None ici", ["None"]) == ["None"]
    assert keyword_hits("octets", ["oct"]) == []  # mot entier seulement
