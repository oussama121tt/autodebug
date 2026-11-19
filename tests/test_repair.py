from __future__ import annotations

from pathlib import Path

import pytest

from autodebug.repair import (
    Candidate,
    PatchFormatError,
    edits_from_proposal,
    generate_candidates,
    parse_search_replace,
    validate_patch,
)
from autodebug.sandbox import Edit
from autodebug.schemas import PatchProposal

TOY = Path(__file__).parent / "fixtures" / "toybugs" / "bug_units_kib" / "repo"
REPRO_FILE = "tests/test_repro_kib.py"
REPRO_CODE = (
    "from pkg.sizes import to_bytes\n\n\ndef test_repro_kib():\n    assert to_bytes(1) == 1024\n"
)
EXISTING = ["tests/test_sizes.py"]


def test_parse_single_block_with_file_header() -> None:
    text = "FILE: pkg/a.py\n<<<<<<< SEARCH\nx = 1\n=======\nx = 2\n>>>>>>> REPLACE\n"
    assert parse_search_replace(text) == [Edit("pkg/a.py", "x = 1", "x = 2")]


def test_parse_uses_last_file_header_before_each_block() -> None:
    text = (
        "FILE: a.py\n<<<<<<< SEARCH\n1\n=======\n2\n>>>>>>> REPLACE\n"
        "FILE: b.py\n<<<<<<< SEARCH\n3\n=======\n4\n>>>>>>> REPLACE\n"
    )
    edits = parse_search_replace(text)
    assert [e.file for e in edits] == ["a.py", "b.py"]


def test_parse_default_file_when_no_header() -> None:
    text = "<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE"
    assert parse_search_replace(text, default_file="m.py")[0].file == "m.py"


def test_parse_errors() -> None:
    with pytest.raises(PatchFormatError, match="sans fichier"):
        parse_search_replace("<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE")
    with pytest.raises(PatchFormatError, match="aucun bloc"):
        parse_search_replace("rien à voir")
    with pytest.raises(PatchFormatError, match="vide"):
        parse_search_replace("FILE: a.py\n<<<<<<< SEARCH\n   \n=======\ny\n>>>>>>> REPLACE")


def test_edits_from_proposal() -> None:
    prop = PatchProposal(edits=[{"file": "a.py", "search": "x", "replace": "y"}])
    assert edits_from_proposal(prop) == [Edit("a.py", "x", "y")]


class FakeLLM:
    def __init__(self) -> None:
        self.temperatures: list[float | None] = []

    def generate(self, node, model, variables, *, temperature=None):
        self.temperatures.append(temperature)
        return PatchProposal(edits=[{"file": "a.py", "search": "x", "replace": f"t{temperature}"}])


def test_generate_candidates_greedy_and_sampled() -> None:
    llm = FakeLLM()
    cands = generate_candidates(llm, {"issue": "bug"})
    assert [c.name for c in cands] == ["greedy", "sample"]
    assert llm.temperatures == [0.0, 0.7]
    assert cands[0].edits[0].replace == "t0.0"


def test_validate_accepts_reference_fix() -> None:
    cand = Candidate("reference", (Edit("pkg/sizes.py", "KIB = 1000", "KIB = 1024"),))
    v = validate_patch(TOY, cand, REPRO_FILE, REPRO_CODE, EXISTING, timeout_s=120)
    assert v.applied and v.passes_repro and v.passes_regression


def test_validate_rejects_noop_patch() -> None:
    cand = Candidate("noop", (Edit("pkg/sizes.py", "KIB = 1000", "KIB = 1000"),))
    v = validate_patch(TOY, cand, REPRO_FILE, REPRO_CODE, EXISTING, timeout_s=120)
    assert v.applied and not v.passes_repro and v.passes_regression


def test_validate_rejects_wrong_fix_that_breaks_regression() -> None:
    cand = Candidate("wrong", (Edit("pkg/sizes.py", "return f", "return None #"),))
    v = validate_patch(TOY, cand, REPRO_FILE, REPRO_CODE, EXISTING, timeout_s=120)
    assert v.applied and not v.passes_repro


def test_validate_reports_unapplicable_edit() -> None:
    cand = Candidate("bad-search", (Edit("pkg/sizes.py", "texte absent", "x"),))
    v = validate_patch(TOY, cand, REPRO_FILE, REPRO_CODE, EXISTING, timeout_s=120)
    assert not v.applied and not v.passes_repro and "0 fois" in v.detail
