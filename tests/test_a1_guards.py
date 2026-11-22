"""E2 : garde-fous anti-fuite, API publique, régime R, boucle de reproduction (sans LLM)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from autodebug import pipeline
from autodebug.pipeline import RealSteps, public_api_violation
from autodebug.schemas import ReproJudge, ReproTest
from autodebug.task_spec import FORBIDDEN_FOR_AGENT, LeakError, agent_view

SRC = Path(__file__).resolve().parents[1] / "src" / "autodebug"


def _full_task() -> dict:
    return {
        "instance_id": "x__y-1",
        "repo": "x/y",
        "base_commit": "abc",
        "problem_statement": "Appeler f() renvoie 0 au lieu de 1.",
        "docker_image": "img",
        "patch": "diff --git a/pkg/m.py b/pkg/m.py\n-solution\n+SOLUTION",
        "test_patch": "diff --git a/tests/test_m.py b/tests/test_m.py",
        "FAIL_TO_PASS": ["tests/test_m.py::test_f"],
        "PASS_TO_PASS": ["tests/test_m.py::test_g"],
        "FAIL_TO_FAIL": [],
        "PASS_TO_FAIL": [],
    }


def test_agent_view_ne_contient_jamais_la_solution() -> None:
    view = agent_view(_full_task())
    assert set(view) == {"instance_id", "repo", "base_commit", "problem_statement", "docker_image"}
    assert not set(view) & set(FORBIDDEN_FOR_AGENT)


def test_agent_view_refuse_une_fuite(monkeypatch: pytest.MonkeyPatch) -> None:
    from autodebug import task_spec

    monkeypatch.setattr(task_spec, "AGENT_FIELDS", ("instance_id", "patch"))
    with pytest.raises(LeakError):
        agent_view(_full_task())


def test_pipeline_ne_lit_jamais_les_champs_caches() -> None:
    """Aucun module du pipeline ne référence les champs cachés (seul le harnais les lit)."""
    interdits = ("test_patch", "FAIL_TO_PASS", "PASS_TO_PASS", "FAIL_TO_FAIL", "PASS_TO_FAIL")
    for path in SRC.glob("*.py"):
        if path.name == "task_spec.py":  # définit la liste interdite, ne la lit pas
            continue
        text = path.read_text(encoding="utf-8")
        for mot in interdits:
            assert mot not in text, f"{path.name} référence {mot}"


def test_public_api_refuse_les_noms_prives() -> None:
    assert public_api_violation("from pkg import _secret\n") is not None
    assert public_api_violation("from pkg._impl import f\n") is not None
    assert public_api_violation("import pkg._impl\n") is not None
    assert public_api_violation("def test_x():\n    assert obj._cache == 1\n") is not None


def test_public_api_accepte_l_api_publique() -> None:
    code = (
        "from pkg.module import f\n"
        "def test_f():\n"
        "    assert f() == 1\n"
        "    assert f.__name__ == 'f'\n"
    )
    assert public_api_violation(code) is None


def test_regime_r_inclut_les_tests_des_fichiers_modifies(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "pkg").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    (tmp_path / "tests" / "test_b.py").write_text("def test_b():\n    pass\n", encoding="utf-8")
    steps = RealSteps(tmp_path, None)
    cand = SimpleNamespace(edits=(SimpleNamespace(file="pkg/a.py"),))
    tests = steps._regression_tests(cand)
    assert "tests/test_a.py" in tests  # fichier modifié -> son test
    assert "tests/test_b.py" in tests  # exécuté pour la SBFL


class _Scripted:
    def __init__(self, scripts: dict[str, list[dict]]) -> None:
        self.scripts = scripts
        self.calls: dict[str, list[dict]] = {}

    def generate(self, node, model, variables=None, **_):
        self.calls.setdefault(node, []).append(dict(variables or {}))
        return model(**self.scripts[node].pop(0))


class _FakeSandbox:
    """Bac à sable factice : le test échoue avec une AssertionError (ou non)."""

    def __init__(self, returncode: int, stdout: str) -> None:
        self.rc = returncode
        self.out = stdout
        self.written: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def write(self, rel: str, content: str) -> None:
        self.written.append(rel)

    def run(self, args):
        return SimpleNamespace(returncode=self.rc, stdout=self.out, stderr="", ok=self.rc == 0)


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "m.py").write_text("def f():\n    return 0\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    return tmp_path


def test_boucle_reproduction_rejette_puis_accepte(tmp_path: Path, monkeypatch) -> None:
    repo = _repo(tmp_path)
    failing = "E   assert 0 == 1\nAssertionError\n"
    llm = _Scripted(
        {
            "reproduce": [
                {"file": "tests/test_r.py", "code": "from pkg import _cache\n"},  # API privée
                {
                    "file": "tests/test_r.py",
                    "code": "from pkg.m import f\n\ndef test_f():\n    assert f() == 1\n",
                },
            ],
            "judge_repro": [{"coherent": True, "raison": "l'échec correspond à l'issue"}],
        }
    )
    sandboxes: list[_FakeSandbox] = []

    def factory(source, timeout_s=None):
        sb = _FakeSandbox(1, failing)
        sandboxes.append(sb)
        return sb

    monkeypatch.setattr(pipeline, "REPRO_TRIES", 3)
    steps = RealSteps(repo, llm, sandbox_factory=factory)
    steps.index_repo(str(repo))
    res = steps.reproduce({"issue_text": "f() renvoie 0"})
    assert res.ok is True
    assert steps.repro_file == "tests/test_r.py"
    # le second essai a reçu le retour du premier rejet
    feedback = llm.calls["reproduce"][1]["feedback"]
    assert "privé" in feedback
    assert len(sandboxes) == 1  # le premier essai n'a même pas atteint le bac à sable


def test_boucle_reproduction_rejet_par_le_juge(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    test_code = "from pkg.m import f\n\ndef test_f():\n    assert f() == 1\n"
    llm = _Scripted(
        {
            "reproduce": [{"file": "tests/test_r.py", "code": test_code}] * 3,
            "judge_repro": [{"coherent": False, "raison": "valeur inventée"}] * 3,
        }
    )
    steps = RealSteps(
        repo, llm, sandbox_factory=lambda s, timeout_s=None: _FakeSandbox(1, "AssertionError\n")
    )
    steps.index_repo(str(repo))
    res = steps.reproduce({"issue_text": "f() renvoie 0"})
    assert res.ok is False
    assert steps.repro_file is None
    assert len(steps.repro_tries) == 3
    assert all(t["rejet"] == "juge" for t in steps.repro_tries)


def test_judge_schema_valide() -> None:
    assert ReproJudge(coherent=True, raison="ok").coherent is True
    assert ReproTest(file="tests/t.py", code="x").file == "tests/t.py"


def test_retour_de_reproduction_contient_l_erreur() -> None:
    out = (
        "FAILED tests/test_x.py::test_x - Na...\n"
        "E   NameError: name 'common' is not defined\n1 failed in 0.1s\n"
    )
    fb = pipeline.repro_feedback("erreur du test lui-même : NameError", out, "warn " * 400)
    assert "NameError: name 'common' is not defined" in fb
    assert "warn warn" not in fb
