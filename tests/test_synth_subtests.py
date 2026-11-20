from __future__ import annotations

from eval.synth.mutate import classify_run, failing_tests

SUBTEST_OUTPUT = (
    "SUBFAILED(args=(7.0,)) tests\\test_more.py::NumericRangeTests::test_repr - AssertionError\n"
    "SUBFAILED(args=(1.0, 7.0)) tests\\test_more.py::NumericRangeTests::test_repr\n"
    "2 failed, 627 passed, 11325 subtests passed in 13.88s\n"
)


def test_subtest_failures_are_read_as_failures() -> None:
    names = failing_tests(SUBTEST_OUTPUT)
    assert names == [("tests\\test_more.py", "NumericRangeTests::test_repr")]
    failing, err = classify_run(1, SUBTEST_OUTPUT)
    assert err is None and failing == names
