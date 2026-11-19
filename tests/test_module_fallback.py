from __future__ import annotations

from pathlib import Path

from autodebug.indexer import RepoIndex, Symbol
from autodebug.indexer.repo_index import _select_for_index

TOY = Path(__file__).parent / "fixtures" / "toyrepo"


def _sym(sid: str, kind: str) -> Symbol:
    return Symbol(
        id=sid,
        kind=kind,
        file="a.py",
        start_line=1,
        end_line=2,
        signature="s",
        docstring="",
        code="",
        content_hash="h",
        parent=None,
        calls=(),
        is_test=False,
    )


def test_select_default_drops_module_symbols() -> None:
    syms = [_sym("a.py::<module>", "module"), _sym("a.py::f", "function")]
    assert [s.kind for s in _select_for_index(syms, module_fallback=False)] == ["function"]


def test_select_fallback_keeps_module_only_without_other_symbols() -> None:
    only_module = [_sym("a.py::<module>", "module")]
    with_function = [_sym("a.py::<module>", "module"), _sym("a.py::f", "function")]
    assert [s.kind for s in _select_for_index(only_module, module_fallback=True)] == ["module"]
    assert [s.kind for s in _select_for_index(with_function, module_fallback=True)] == ["function"]


def test_default_index_has_no_module_symbols(tmp_path: Path) -> None:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "c")
    idx.build()
    assert not any(s.kind == "module" for s in idx.symbols.values())
    assert "pkg/__init__.py" not in {s.file for s in idx.symbols.values()}


def test_fallback_index_adds_module_only_for_files_without_symbols(tmp_path: Path) -> None:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "c", module_fallback=True)
    idx.build()
    modules = {s.file for s in idx.symbols.values() if s.kind == "module"}
    assert "pkg/__init__.py" in modules  # docstring seule : aucun autre symbole
    assert "pkg/parser.py" not in modules  # fichier avec classes et fonctions : pas de module


def test_fallback_never_outranks_functions(tmp_path: Path) -> None:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "c", module_fallback=True)
    idx.build()
    hits = idx.search("parse http response status line headers", k=20)
    parser_hits = [s.kind for s, _ in hits if s.file == "pkg/parser.py"]
    assert parser_hits and "module" not in parser_hits


def test_default_search_unchanged_by_module_code(tmp_path: Path) -> None:
    idx = RepoIndex(TOY, cache_dir=tmp_path / "c")
    idx.build()
    assert all(s.kind != "module" for s, _ in idx.search("import constant", k=20))
