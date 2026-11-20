from __future__ import annotations

import random
from pathlib import Path

from eval.synth.guided import _resolve, _test_modules, covering_tests
from eval.synth.mutate import Site, sample_sites

MODULE = """def f(x):
    if x is None:
        return 0
    return g(
        x,
        7,
    )


def g(a, b):
    return a + b


def unused():
    return 3
"""


def _tree(root: Path) -> None:
    (root / "test").mkdir()
    (root / "test" / "test_cli.py").write_text("", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (root / "tests" / "test_recipes.py").write_text("", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "lib.py").write_text("", encoding="utf-8")


def test_labels_resolve_to_pytest_identifiers(tmp_path: Path) -> None:
    _tree(tmp_path)
    mods = _test_modules(tmp_path)
    assert _resolve("test_cli.test_inprocess", mods) == "test/test_cli.py::test_inprocess"
    assert (
        _resolve("tests.test_recipes.AllEqual.test_empty", mods)
        == "tests/test_recipes.py::AllEqual::test_empty"
    )
    # mixin défini dans tests/__init__.py -> dossier des tests
    assert _resolve("tests.CacheTestMixin.test_clear", mods) == "tests/"


def test_source_files_are_not_test_targets(tmp_path: Path) -> None:
    _tree(tmp_path)
    full, base = _test_modules(tmp_path)
    assert "src.lib" not in full and "lib" not in base


def test_covering_tests_uses_statement_span() -> None:
    cmap = {"fichiers": {"pkg/mod.py": {"12": ["tests/test_a.py::test_x"]}}}
    # littéral en ligne 10, instruction de 10 à 12 : la ligne 12 exécutée suffit
    site = Site("constante", "pkg/mod.py", "f", 10, 0, 1, "1->2", 10, 12)
    assert covering_tests(cmap, site) == ["tests/test_a.py::test_x"]
    never = Site("constante", "pkg/mod.py", "f", 20, 0, 1, "1->2", 20, 20)
    assert covering_tests(cmap, never) is None


def test_every_selected_site_has_a_covering_test(tmp_path: Path) -> None:
    """Sélection : seuls des sites couverts sont tirés ; chacun a au moins une fonction de test."""
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / ".github").mkdir()
    (repo / "pkg" / "mod.py").write_text(MODULE, encoding="utf-8", newline="\n")
    (repo / ".github" / "bench.py").write_text("def b():\n    return 9\n", encoding="utf-8")
    # f et g sont exécutées ; « unused » ne l'est jamais. L'appel de f s'étend sur les lignes 4-7 :
    # coverage n'enregistre que la ligne 4 (la ligne 6 contient le littéral 7).
    cmap = {
        "fichiers": {
            "pkg/mod.py": {
                "2": ["tests/test_m.py::test_f"],
                "3": ["tests/test_m.py::test_f"],
                "4": ["tests/test_m.py::test_f"],
                "9": ["tests/test_m.py::test_g"],
            }
        }
    }

    def keep(site: Site) -> bool:
        return covering_tests(cmap, site) is not None

    chosen = sample_sites(repo, random.Random(42), keep=keep)
    assert chosen, "aucun site retenu"
    for rel, _source, site in chosen:
        assert rel == "pkg/mod.py", rel  # .github écarté : pas dans la carte
        assert covering_tests(cmap, site), site  # jamais un site non couvert
        assert site.function != "unused"
