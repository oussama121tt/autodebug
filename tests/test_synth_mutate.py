from __future__ import annotations

import ast

from eval.synth.mutate import (
    apply_site,
    enumerate_sites,
    failing_tests,
    issue_from_output,
    remove_functions,
)

SRC = """def helper(items, flag):
    if items is None:
        return 0
    if len(items) < 3 and flag or flag:
        return 1
    return items[1] + 1


def public(items):
    return helper(items, True) == 2
"""


def _site(op: str):
    return next(s for s in enumerate_sites("pkg/mod.py", SRC) if s.op == op)


def test_each_operator_gives_valid_different_source() -> None:
    for op in ["comparaison", "borne", "garde_none", "constante", "bool", "return_anticipe"]:
        site = _site(op)
        mutated = apply_site(SRC, site)
        assert mutated != SRC, op
        ast.parse(mutated)  # doit rester du Python valide


def test_sites_never_in_test_files_and_have_function_owner() -> None:
    sites = enumerate_sites("pkg/mod.py", SRC)
    assert sites and all(s.function in {"helper", "public"} for s in sites)


def test_comparison_inversion_changes_only_the_operator() -> None:
    site = next(
        s
        for s in enumerate_sites("pkg/mod.py", SRC)
        if s.op == "comparaison" and s.detail == "==->!="
    )
    mutated = apply_site(SRC, site)
    assert "return helper(items, True) != 2" in mutated


def test_failing_tests_parses_pytest_summary() -> None:
    out = (
        "FAILED tests/test_a.py::test_one - assert 1 == 2\nFAILED tests/test_b.py::test_p[3] - x\n"
    )
    assert failing_tests(out) == [("tests/test_a.py", "test_one"), ("tests/test_b.py", "test_p")]


def test_issue_built_from_assertion_without_naming_mutated_function() -> None:
    out = (
        "E       assert 1000 == 1024\n"
        "E        +  where 1000 = to_bytes(1)\n"
        "FAILED tests/test_s.py::test_b - assert 1000 == 1024\n"
    )
    issue = issue_from_output(out, func_name="kib_scale", file_rel="pkg/sizes.py")
    assert issue is not None
    assert "`to_bytes(1)`" in issue and "1000" in issue and "1024" in issue
    assert "kib_scale" not in issue and "sizes.py" not in issue


def test_issue_rejected_when_call_is_the_mutated_function() -> None:
    out = "E       assert 1000 == 1024\nE        +  where 1000 = to_bytes(1)\n"
    assert issue_from_output(out, func_name="to_bytes", file_rel="pkg/sizes.py") is None


def test_remove_functions_drops_named_tests_only() -> None:
    src = "def test_a():\n    pass\n\n\ndef test_b():\n    pass\n"
    out = remove_functions(src, {"test_a"})
    assert "def test_a" not in out and "def test_b" in out
