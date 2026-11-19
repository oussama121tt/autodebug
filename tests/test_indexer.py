from __future__ import annotations

from pathlib import Path

import pytest

from autodebug import cli
from autodebug.indexer import RepoIndex
from autodebug.indexer.symbols import is_test_path, parse_python_source
from autodebug.indexer.tokens import split_identifiers

TOY = Path(__file__).parent / "fixtures" / "toyrepo"


@pytest.fixture()
def index(tmp_path: Path) -> RepoIndex:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "cache")
    idx.build()
    return idx


def test_split_identifiers_snake_camel_and_digits() -> None:
    assert split_identifiers("parse_http_response") == [
        "parse_http_response",
        "parse",
        "http",
        "response",
    ]
    assert "httpservererror" in split_identifiers("HTTPServerError")
    assert "server" in split_identifiers("HTTPServerError")
    assert split_identifiers("a x") == []  # longueur minimale 2


def test_is_test_path() -> None:
    assert is_test_path("tests/check_x.py")
    assert is_test_path("pkg/test_core.py")
    assert is_test_path("pkg/core_test.py")
    assert not is_test_path("pkg/core.py")


def test_parse_extracts_classes_methods_calls_and_docstrings() -> None:
    src = (
        b'class A(B):\n    """Doc A."""\n    def m(self, x):\n        """Doc m."""\n'
        b"        return f(x).g()\n\ndef f(x):\n    return x\n"
    )
    syms = {s.id: s for s in parse_python_source("mod.py", src)}
    assert syms["mod.py::A"].kind == "class"
    assert syms["mod.py::A"].docstring == "Doc A."
    assert syms["mod.py::A.m"].kind == "method"
    assert syms["mod.py::A.m"].parent == "A"
    assert syms["mod.py::A.m"].signature == "def m(self, x)"
    assert set(syms["mod.py::A.m"].calls) == {"f", "g"}
    assert syms["mod.py::f"].kind == "function"
    assert syms["mod.py::f"].start_line == 7


def test_module_pseudo_symbol_holds_module_level_code() -> None:
    src = b'"""Doc du module."""\nimport os\nLIMIT = 42\n\ndef f():\n    return LIMIT\n'
    syms = {s.id: s for s in parse_python_source("cfg/settings.py", src)}
    mod = syms["cfg/settings.py::<module>"]
    assert mod.kind == "module"
    assert mod.docstring == "Doc du module."
    assert "LIMIT = 42" in mod.code and "import os" in mod.code
    assert "def f" not in mod.code  # le corps des définitions reste dans leurs symboles


def test_module_code_is_truncated() -> None:
    big = ("X = 1\n" * 2000).encode()
    mod = next(s for s in parse_python_source("big.py", big) if s.kind == "module")
    assert mod.code.endswith("[tronqué]")


def test_parse_tolerates_broken_code() -> None:
    syms = parse_python_source("broken.py", b"def ok():\n    return 1\n\ndef (:\n")
    assert any(s.id == "broken.py::ok" for s in syms)


def test_build_finds_expected_symbols(index: RepoIndex) -> None:
    assert "pkg/parser.py::HttpParser.parse_status_line" in index.symbols
    assert "pkg/utils.py::tokenize_identifier" in index.symbols
    defs = index.find_definition("tokenize_identifier")
    assert [d.file for d in defs] == ["pkg/utils.py"]


def test_neighbors_callers_and_callees(index: RepoIndex) -> None:
    nb = index.neighbors("pkg/utils.py::tokenize_identifier")
    assert [s.id for s in nb["callers"]] == ["pkg/parser.py::HttpParser.parse_status_line"]
    nb2 = index.neighbors("pkg/parser.py::parse_http_response")
    assert "pkg/parser.py::HttpParser.parse_status_line" in [s.id for s in nb2["callees"]]


def test_tests_for_reaches_test_within_depth(index: RepoIndex) -> None:
    tests = index.tests_for("pkg/utils.py::tokenize_identifier", max_depth=3)
    assert "tests/check_parser.py::check_parse_http_response" in [t.id for t in tests]
    assert index.tests_for("pkg/utils.py::tokenize_identifier", max_depth=1) == []


def test_skeleton_lists_signatures(index: RepoIndex) -> None:
    lines = index.skeleton("pkg/parser.py")
    assert any("def parse_http_response(raw)" in line for line in lines)
    assert any("class HttpParser" in line for line in lines)


def test_symbol_at_returns_innermost(index: RepoIndex) -> None:
    text = (TOY / "pkg" / "parser.py").read_text(encoding="utf-8").splitlines()
    line = next(i + 1 for i, t in enumerate(text) if "return tokenize_identifier(raw)" in t)
    sym = index.symbol_at("pkg/parser.py", line)
    assert sym is not None and sym.id == "pkg/parser.py::HttpParser.parse_status_line"


def test_search_ranks_relevant_symbol_first(index: RepoIndex) -> None:
    results = index.search("split snake case identifiers into words", k=5)
    assert results and results[0][0].id == "pkg/utils.py::tokenize_identifier"


def test_search_empty_query_returns_nothing(index: RepoIndex) -> None:
    assert index.search("   ") == []


def test_second_build_uses_cache(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    first = RepoIndex(TOY, cache_dir=cache).build()
    second = RepoIndex(TOY, cache_dir=cache).build()
    assert first.cache_hits == 0
    assert second.cache_hits == second.files == first.files
    assert second.symbols == first.symbols


def test_cli_index_and_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr(cli, "index_cache_dir", lambda: tmp_path / "cache")
    assert cli.main(["index", str(TOY)]) == 0
    assert "symboles" in capsys.readouterr().out
    assert cli.main(["search", str(TOY), "tokenize identifier", "-k", "3"]) == 0
    out = capsys.readouterr().out
    assert "pkg/utils.py:" in out.splitlines()[1]


def test_cli_version(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert "autodebug 0.1.0" in capsys.readouterr().out
