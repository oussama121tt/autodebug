"""Banc des jouets (F) : contrat du second agent (meta.json, issue.md, oracle/patch.diff,
oracle/test_hidden.py), cible dérivée du patch, mesure « corrige vraiment », vérificateur."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

import pytest
from eval import toybugs_eval as te

PATCH = """--- a/pkg/m.py
+++ b/pkg/m.py
@@ -1,2 +1,2 @@
 def double(x):
-    return x + x + 1
+    return x + x
"""


def _case(root: Path, name: str = "bug_double", *, hidden: bool = True, meta: bool = True) -> Path:
    c = root / name
    (c / "repo" / "pkg").mkdir(parents=True)
    (c / "repo" / "tests").mkdir()
    (c / "repo" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (c / "repo" / "pkg" / "m.py").write_text(
        "def double(x):\n    return x + x + 1\n", encoding="utf-8"
    )
    (c / "repo" / "tests" / "test_m.py").write_text(
        "from pkg.m import double\n\n\ndef test_nom():\n    assert double.__name__ == 'double'\n",
        encoding="utf-8",
    )
    (c / "issue.md").write_text("double(2) renvoie 5 au lieu de 4", encoding="utf-8")
    (c / "oracle").mkdir()
    (c / "oracle" / "patch.diff").write_text(PATCH, encoding="utf-8")
    if hidden:
        (c / "oracle" / "test_hidden.py").write_text(
            "from pkg.m import double\n\n\ndef test_double():\n    assert double(2) == 4\n",
            encoding="utf-8",
        )
    if meta:
        (c / "meta.json").write_text(
            json.dumps({"famille": "arithmetique", "difficulte": "simple", "titre": "t"}),
            encoding="utf-8",
        )
    return c


def test_decouverte_et_meta(tmp_path, monkeypatch):
    monkeypatch.setattr(te, "TOYBUGS", tmp_path)
    c = _case(tmp_path)
    _case(tmp_path, "sans_oracle_ni_issue").joinpath("issue.md").unlink()
    assert [p.name for p in te.case_dirs()] == ["bug_double"]
    assert te.issue_path(c).name == "issue.md" and te.patch_path(c).name == "patch.diff"
    assert te.meta_of(c)["famille"] == "arithmetique"
    assert te.meta_of(tmp_path / "absent") == {}


def test_les_27_jouets_sont_decouverts():
    cases = te.case_dirs()
    assert len(cases) == 27
    old = next(p for p in cases if p.name == "bug_pagination")
    assert te.issue_path(old).name == "issue.txt" and te.patch_path(old).name == "reference.patch"
    assert te.hidden_test_path(old) is not None  # ajouté par f-donnees
    assert te.meta_of(old)["famille"] and te.meta_of(old)["difficulte"]
    new = [p for p in cases if p.name not in te.HISTORIQUES]
    assert len(new) == 24 and all(te.issue_path(p).name == "issue.md" for p in new)


def test_cibles_des_27_jouets_toutes_trouvees():
    """Chaque jouet a une fonction cible (déduite du patch ou de CRITERES) : jamais ignoré."""
    for case in te.case_dirs():
        spec = te.spec_for(case)
        assert spec and spec["symbol"] and spec["file"].endswith(".py"), case.name


def test_cible_derivee_du_patch(tmp_path):
    spec = te.derive_spec(_case(tmp_path))
    assert spec["symbol"] == "double" and spec["file"] == "pkg/m.py" and spec["mecanisme"] == []
    cause = {"symbol": "double", "file": "pkg/m.py", "cause": "x", "evidence": []}
    assert te.judge_explanation(spec, cause)["explication_correcte"] is True  # symbole + fichier
    assert (
        te.judge_explanation(spec, {**cause, "file": "pkg/z.py"})["explication_correcte"] is False
    )


def _final(search: str, replace: str, selected: bool = True) -> dict:
    return {
        "selected": "greedy-t0" if selected else None,
        "patches": [{"name": "greedy-t0", "edits": [["pkg/m.py", search, replace]]}],
    }


def test_corrige_vraiment(tmp_path):
    c = _case(tmp_path)
    good = te.hidden_test_result(c, _final("x + x + 1", "x + x"))
    assert good["mesure"] is True and good["corrige_vraiment"] is True
    bad = te.hidden_test_result(c, _final("x + x + 1", "x + x + 2"))
    assert bad["corrige_vraiment"] is False  # passe peut-être la reproduction, pas le test caché
    none = te.hidden_test_result(c, _final("x + x + 1", "x + x", selected=False))
    assert none["corrige_vraiment"] is False and "aucun patch" in none["raison"]


def test_sans_test_cache_non_mesure(tmp_path):
    c = _case(tmp_path, hidden=False)
    res = te.hidden_test_result(c, _final("x + x + 1", "x + x"))
    assert res["mesure"] is False and "corrige_vraiment" not in res  # jamais un 0 inventé


def test_la_mesure_s_arrete_si_le_verificateur_echoue(monkeypatch, capsys):
    monkeypatch.setattr(te, "run_verifier", lambda only=None: 1)
    called = []
    monkeypatch.setattr(te, "LLMClient", lambda *a, **k: called.append("llm"))
    assert te.main(["--tag", "x"]) == 3
    assert "ARRÊT" in capsys.readouterr().out and not called  # aucun appel LLM


def test_historiques_rapportes_a_part():
    rows = [
        {
            "historique": h,
            "reproduction": {"reproduction_ok": True},
            "rang_bonne_fonction": 1,
            "explication": {"explication_correcte": True},
            "statut_patch": "vérifié par reproduction",
            "corrige_vraiment": {"mesure": True, "corrige_vraiment": ok},
        }
        for h, ok in ((True, True), (False, False), (False, True))
    ]
    new = te.summarize([r for r in rows if not r["historique"]])
    old = te.summarize([r for r in rows if r["historique"]])
    assert (new["cas"], old["cas"]) == (2, 1)
    assert new["corrige_vraiment"] == 1 and new["corrige_vraiment_mesure_sur"] == 2


def events_to(sink: list[dict]):
    def emit(kind: str, **data) -> None:
        sink.append({"kind": kind, **data})

    return emit


def test_run_case_lit_issue_md_puis_issue_txt(tmp_path):
    from autodebug.pipeline import run_case

    class Stop(Exception):
        pass

    class NoLLM:
        def generate(self, *a, **k):
            raise Stop

    for name, text in (("issue.md", "version md"), ("issue.txt", "version txt")):
        case = tmp_path / name.replace(".", "_")
        (case / "repo" / "pkg").mkdir(parents=True)
        (case / "repo" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (case / "repo" / "pkg" / "m.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        (case / name).write_text(text, encoding="utf-8")
        events: list[dict] = []
        with contextlib.suppress(Stop):
            run_case(case, NoLLM(), emitter=events_to(events))
        start = next(e for e in events if e["kind"] == "step_end" and e["step"] == "ingest")
        assert start["chars"] == len(text)


@pytest.mark.parametrize("flag", [True, False])
def test_run_case_accepte_le_drapeau_f3(flag):
    import inspect

    from autodebug.pipeline import run_case

    assert "f3" in inspect.signature(run_case).parameters and isinstance(flag, bool)
