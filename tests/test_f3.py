"""F3 : les trois corrections de l'agent (aucune n'utilise la solution)."""

from __future__ import annotations

from pathlib import Path

from autodebug.context import (
    import_path,
    issue_static_ranking,
    patch_source,
    patch_windows,
    reproduction_context,
)
from autodebug.events import EventEmitter, read_events
from autodebug.graph import Candidate, FakeSteps, build_graph
from autodebug.indexer import RepoIndex
from autodebug.pipeline import RealSteps, run_case

TOY = Path(__file__).parent / "fixtures" / "toybugs" / "bug_pagination"


def _tree(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


# ---------- chemin d'import réel ----------


def test_import_path_paquet_simple_src_et_plat(tmp_path):
    _tree(
        tmp_path,
        {
            "pkg/__init__.py": "",
            "pkg/mod.py": "",
            "pkg/sub/__init__.py": "",
            "pkg/sub/deep.py": "",
            "src/lib1/__init__.py": "",
            "src/lib1/core.py": "",
            "src/plat.py": "",
            "script.py": "",
            "ns/inner/x.py": "",
        },
    )
    assert import_path("pkg/mod.py", tmp_path) == "pkg.mod"
    assert import_path("pkg/sub/deep.py", tmp_path) == "pkg.sub.deep"
    assert import_path("src/lib1/core.py", tmp_path) == "lib1.core"  # disposition « src »
    assert import_path("src/plat.py", tmp_path) == "plat"
    assert import_path("script.py", tmp_path) == "script"
    assert import_path("pkg/__init__.py", tmp_path) == "pkg"
    assert import_path("ns/inner/x.py", tmp_path) == "ns.inner.x"  # espace de noms, sans __init__


def test_contexte_de_reproduction_ajoute_imports_et_tests(tmp_path):
    repo = _tree(
        tmp_path,
        {
            "src/pkg/__init__.py": "",
            "src/pkg/m.py": "def f():\n    return 1\n",
            "tests/test_m.py": "from pkg.m import f\n\n\ndef test_f():\n    assert f() == 1\n",
        },
    )
    idx = RepoIndex(repo, exclude_tests=True)
    idx.build()
    syms = [s for s, _ in idx.search("f renvoie", k=3)]
    ctx = reproduction_context("# base", syms, repo, ["tests/test_m.py", "absent.py"])
    assert "from pkg.m import f" in ctx  # et non « src.pkg.m »
    assert "Test existant du module : tests/test_m.py" in ctx and "assert f() == 1" in ctx
    assert ctx.startswith("# base") and "absent.py" not in ctx


# ---------- fenêtres pour le patch ----------

LONG = "\n".join(
    ["import os", "", "CONST = 1", ""]
    + [f"def filler_{i}():\n    return {i}\n" for i in range(150)]  # ~450 lignes de remplissage
    + ["def buggy(x):", "    y = x + 1", "    return y - 1  # la ligne fautive", ""]
    + [f"def tail_{i}():\n    return {i}\n" for i in range(5)]
)


def test_fichier_court_donne_en_entier():
    text = "a = 1\nb = 2\n"
    assert patch_source(text, [(1, 1)]) == "a = 1\nb = 2"


def test_fichier_long_fenetres_autour_de_la_fonction():
    lines = LONG.splitlines()
    n = lines.index("def buggy(x):") + 1
    src = patch_source(LONG, [(n, n + 2)], focus_line=n + 2, first_def=5)
    assert len(lines) > 400
    assert "return y - 1  # la ligne fautive" in src  # la fonction fautive est dans le contexte
    assert "import os" in src and "# lignes 1-" in src  # imports de tête
    assert "def filler_80()" not in src  # le remplissage lointain n'y est pas
    assert len(src.splitlines()) < 80
    # l'ancien comportement (400 premières lignes) ratait la fonction
    assert "la ligne fautive" not in "\n".join(lines[:400])


def test_fenetres_fusionnees_et_bornees():
    wins = patch_windows(1000, [(100, 110), (112, 120), (500, 900)], focus_line=700, first_def=None)
    assert wins[0] == (94, 126)  # deux fonctions proches fusionnées
    a, b = wins[1]
    assert b - a + 1 <= 160 and a <= 700 <= b  # fonction très longue : autour de la ligne fautive


def test_sans_fonction_localisee_comportement_d_origine():
    assert patch_source(LONG, []).count("\n") == 399


# ---------- liste de secours ----------


def test_signal_statique_de_l_issue(tmp_path):
    repo = _tree(
        tmp_path,
        {
            "pkg/__init__.py": "",
            "pkg/a.py": "def alpha():\n    return beta()\n\n\ndef beta():\n    return None.x\n",
        },
    )
    idx = RepoIndex(repo, exclude_tests=True)
    idx.build()
    trace = 'Traceback:\n  File "pkg/a.py", line 6, in beta\nAttributeError'
    assert issue_static_ranking(idx, trace)[0].endswith("beta")
    assert issue_static_ranking(idx, "L'appel de `alpha()` plante")[0].endswith("alpha")
    assert issue_static_ranking(idx, "rien de précis ici") == []


class _FallbackSteps(FakeSteps):
    def localize_fallback(self, state):
        self.calls.append("localize_fallback")
        return [Candidate(file="pkg/mod.py", symbol="f", score=0.5)]


def test_graphe_localisation_de_secours_puis_abandon():
    steps = _FallbackSteps(repro_results=[False, False, False])
    final = build_graph(steps).invoke({"issue_text": "x", "repo_path": "."})
    assert final["status"] == "abandonne" and final["candidates"][0].symbol == "f"
    assert steps.calls[-1] == "localize_fallback" and "localize" not in steps.calls
    assert not final["repro_ok"]


def test_graphe_sans_secours_inchange():
    steps = FakeSteps(repro_results=[False, False, False])
    final = build_graph(steps).invoke({"issue_text": "x", "repo_path": "."})
    assert final["status"] == "abandonne" and not final.get("candidates")


class _BadRepro:
    """LLM dont les tests de reproduction sont toujours rejetés (nom privé)."""

    def generate(self, node, model, variables=None, **_):
        assert node == "reproduce"
        return model(file="tests/test_r.py", code="from pkg.pagination import _hidden\n")


def test_pipeline_reproduction_echouee_calcule_quand_meme_la_localisation(tmp_path):
    em = EventEmitter(tmp_path / "e.jsonl")
    final, _ = run_case(TOY, _BadRepro(), emitter=em)
    assert final["status"] == "abandonne" and not final["repro_ok"]
    assert final["candidates"], "la liste de secours doit être calculée"
    assert final["candidates"][0]["symbol"] == "paginate"  # le bon symbole, par BM25 seul
    loc = next(e for e in read_events(tmp_path / "e.jsonl") if e["kind"] == "localize_result")
    assert loc["fallback"] is True and loc["sbfl"] is False


def test_drapeau_f3():
    assert RealSteps(TOY / "repo", _BadRepro(), f3=False).f3 is False
    assert RealSteps(TOY / "repo", _BadRepro()).f3 is True


# ---------- drapeaux F3 : chaque fonctionnalité s'active séparément ----------


def test_parse_f3():
    import pytest

    from autodebug.pipeline import parse_f3

    assert parse_f3(True) == parse_f3("toutes") == {"secours", "fenetres", "repro"}
    assert parse_f3(False) == parse_f3("aucune") == frozenset()
    assert parse_f3("repro,secours") == {"repro", "secours"}
    with pytest.raises(ValueError):
        parse_f3("inconnue")


def test_sans_secours_la_reproduction_echouee_n_a_pas_de_candidats(tmp_path):
    """Défaut constaté le 23/11 : « --sans-f3 » lançait quand même la localisation de secours."""
    final, steps = run_case(TOY, _BadRepro(), f3="aucune")
    assert final["status"] == "abandonne" and not final.get("candidates")
    assert not any("secours" in line for line in final["log"])
    assert steps.features == frozenset()
    final2, _ = run_case(TOY, _BadRepro(), f3="secours")
    assert final2["candidates"] and any("secours" in line for line in final2["log"])


def test_fonctionnalites_independantes():
    only_windows = RealSteps(TOY / "repo", _BadRepro(), f3="fenetres")
    assert only_windows.features == {"fenetres"} and only_windows.localize_fallback is None
    assert callable(RealSteps(TOY / "repo", _BadRepro(), f3="secours").localize_fallback)


# ---------- ablation : localisation BM25 seule (désactivée par défaut) ----------


def test_loc_par_defaut_complete_et_valeur_inconnue_refusee():
    import pytest

    assert RealSteps(TOY / "repo", _BadRepro()).loc == "complete"
    assert RealSteps(TOY / "repo", _BadRepro(), loc="bm25").loc == "bm25"
    with pytest.raises(ValueError):
        RealSteps(TOY / "repo", _BadRepro(), loc="autre")


GOOD_TEST = (
    "from pkg.pagination import paginate\n\n\n"
    "def test_p():\n    assert paginate(list(range(10)), 5, 1) == [0, 1, 2, 3, 4]\n"
)


class _GoodRepro:
    """LLM scripté : un bon test de reproduction, une cause et un patch minimal."""

    def generate(self, node, model, variables=None, **_):
        if node == "reproduce":
            return model(file="tests/test_repro_p.py", code=GOOD_TEST)
        if node == "judge_repro":
            return model(coherent=True, raison="ok")
        if node == "explain":
            return model(cause="borne", file="pkg/pagination.py", symbol="paginate", line=9)
        edit = {"file": "pkg/pagination.py", "search": "page_size - 1\n", "replace": "page_size\n"}
        return model(edits=[edit])


def test_ablation_bm25_ne_lance_ni_pile_ni_sbfl(tmp_path):
    em = EventEmitter(tmp_path / "e.jsonl")
    final, steps = run_case(TOY, _GoodRepro(), emitter=em, loc="bm25")
    loc = next(e for e in read_events(tmp_path / "e.jsonl") if e["kind"] == "localize_result")
    assert loc["ablation"] == "bm25" and loc["sbfl"] is False and loc["failed"] == []
    for c in loc["candidates"]:  # aucun signal de pile ni de SBFL
        assert c["signals"]["pile"]["rank"] is None and c["signals"]["sbfl"]["rank"] is None
        assert c["signals"]["bm25"]["rank"] is not None
    assert final["candidates"][0]["symbol"] == "paginate" and steps.last_frames == []
    assert final["selected"] == "greedy-t0"  # le reste du pipeline est inchangé


def test_defaut_inchange_pile_et_sbfl_actives(tmp_path):
    em = EventEmitter(tmp_path / "e.jsonl")
    run_case(TOY, _GoodRepro(), emitter=em)  # loc par défaut
    loc = next(e for e in read_events(tmp_path / "e.jsonl") if e["kind"] == "localize_result")
    assert "ablation" not in loc and loc["sbfl"] is True
