from __future__ import annotations

from pathlib import Path

from autodebug.indexer import RepoIndex

TOY = Path(__file__).parent / "fixtures" / "toyrepo"


def test_default_keeps_test_symbols(tmp_path: Path) -> None:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "c")
    idx.build()
    assert any(s.is_test for s in idx.symbols.values())
    assert "tests/check_parser.py::check_parse_http_response" in idx.symbols


def test_exclude_tests_removes_test_symbols_and_files(tmp_path: Path) -> None:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "c", exclude_tests=True)
    idx.build()
    assert not any(s.is_test for s in idx.symbols.values())
    assert "tests/check_parser.py" not in {s.file for s in idx.symbols.values()}
    assert "pkg/parser.py::HttpParser" in idx.symbols  # le code applicatif reste


def test_exclude_tests_shrinks_bm25_corpus(tmp_path: Path) -> None:
    full = RepoIndex(TOY, cache_dir=tmp_path / "c")
    full.build()
    light = RepoIndex(TOY, cache_dir=tmp_path / "c", exclude_tests=True)
    light.build()
    assert len(light.symbols) < len(full.symbols)
    hits = light.search("check parse http response", k=20)
    assert all(not s.is_test for s, _ in hits)
