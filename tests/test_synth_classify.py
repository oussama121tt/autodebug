from __future__ import annotations

import sys
from pathlib import Path

from eval.synth.guided import collect_index, refine_map
from eval.synth.mutate import REJECT_TOOL, classify_run

MIXIN_MODULE = (
    "class Mixin:\n"
    "    def test_x(self):\n"
    "        assert True\n"
    "\n"
    "\n"
    "class TestSub(Mixin):\n"
    "    pass\n"
)


def test_zero_executed_tests_is_a_tool_error_not_no_failure() -> None:
    # « no tests ran » (code 5) : jamais un verdict « aucun échec »
    assert classify_run(5, "no tests ran in 0.04s") == ([], REJECT_TOOL)
    # code 0 sans résumé de tests exécutés : erreur d'outillage
    assert classify_run(0, "") == ([], REJECT_TOOL)
    # exécuté, aucun échec : valide
    assert classify_run(0, "1 passed in 0.1s") == ([], None)
    # échec lisible
    failing, err = classify_run(1, "FAILED tests/t.py::test_a - x\n1 failed, 2 passed in 0.2s")
    assert err is None and failing == [("tests/t.py", "test_a")]


def test_mixin_identifier_expands_to_collected_subclass_tests(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_m.py").write_text(MIXIN_MODULE, encoding="utf-8", newline="\n")
    index = collect_index(tmp_path, Path(sys.executable))
    assert index[("tests/test_m.py", "test_x")] == ["tests/test_m.py::TestSub::test_x"]
    cmap_path = tmp_path / "map.json"
    cmap_path.write_text(
        '{"fichiers": {"m.py": {"3": ["tests/test_m.py::Mixin::test_x"]}}}', encoding="utf-8"
    )
    refined = refine_map(tmp_path, Path(sys.executable), cmap_path)
    assert refined["fichiers"]["m.py"]["3"] == ["tests/test_m.py::TestSub::test_x"]
