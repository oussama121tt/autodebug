from __future__ import annotations

import math
from pathlib import Path

from autodebug.indexer import RepoIndex
from autodebug.localize import (
    ochiai,
    parse_frames,
    parse_test_results,
    rrf_fuse,
    sbfl_ranking,
    stack_ranking,
)
from autodebug.pipeline import classify_repro

TOY = Path(__file__).parent / "fixtures" / "toyrepo"


def test_rrf_prefers_items_ranked_high_in_several_lists() -> None:
    fused = rrf_fuse([["a", "b", "c"], ["b", "a"], ["b"]])
    assert fused[0].symbol == "b"
    expected_b = 1 / 62 + 1 / 61 + 1 / 61
    assert math.isclose(fused[0].score, round(expected_b, 6))


def test_ochiai_values() -> None:
    assert ochiai(0, 5, 1) == 0.0
    assert math.isclose(ochiai(1, 0, 1), 1.0)
    assert math.isclose(ochiai(1, 1, 1), 1 / math.sqrt(2))


def test_parse_test_results_from_rA_summary() -> None:
    out = (
        "PASSED tests/test_a.py::test_ok\n"
        "FAILED tests/test_r.py::test_repro - AssertionError\n"
        "ERROR tests/test_c.py::test_collect - ImportError"
    )
    failed, passed = parse_test_results(out)
    assert failed == ["test_collect", "test_repro"]
    assert passed == ["test_ok"]


def test_parse_frames_from_short_traceback() -> None:
    out = "pkg/sizes.py:7: in to_bytes\n    return int(size_kib * KIB)\npkg/x.py:3: in f\n"
    assert parse_frames(out) == [("pkg/sizes.py", 7), ("pkg/x.py", 3)]


def test_stack_ranking_innermost_first_and_skips_module() -> None:
    idx = RepoIndex(TOY, cache_dir=None)
    idx.build()
    frames = [("pkg/parser.py", 14), ("pkg/utils.py", 6)]
    ranked = stack_ranking(idx, frames)
    assert ranked[0] == "pkg/utils.py::tokenize_identifier"
    assert all(not s.endswith("<module>") for s in ranked)


def test_sbfl_ranks_function_covered_only_by_failing_test_first() -> None:
    idx = RepoIndex(TOY, cache_dir=None)
    idx.build()
    tok = idx.symbols["pkg/utils.py::tokenize_identifier"]
    other = idx.symbols["pkg/utils.py::rrf_fuse"]
    coverage = {
        "files": {
            "pkg/utils.py": {
                "contexts": {
                    str(tok.start_line + 1): ["test_repro"],  # couverte par le test qui échoue
                    str(other.start_line + 1): ["test_repro", "test_ok"],
                }
            }
        }
    }
    ranking = sbfl_ranking(idx, coverage, failed=["test_repro"], passed=["test_ok"])
    assert ranking[0] == "pkg/utils.py::tokenize_identifier"
    assert "pkg/utils.py::rrf_fuse" in ranking


def test_classify_repro_accepts_assertion_only() -> None:
    ok, _ = classify_repro("E   AssertionError: assert 1 == 2\n1 failed", returncode=1)
    assert ok
    # pytest réécrit les assert : pas de mot AssertionError, mais une assertion
    rewritten = "E       assert 1000 == 1024\nFAILED tests/t.py::test_x - assert 1000 == 1024"
    assert classify_repro(rewritten, returncode=1)[0]


def test_classify_repro_rejects_import_and_pass() -> None:
    assert not classify_repro("ModuleNotFoundError: No module named x", returncode=1)[0]
    assert not classify_repro("1 passed", returncode=0)[0]
    assert not classify_repro("collected 0 items", returncode=5)[0]
    assert not classify_repro("E   AttributeError: 'NoneType'", returncode=1)[0]
