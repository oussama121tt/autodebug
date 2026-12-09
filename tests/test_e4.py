"""E4 : mesures du rapport et lecture du patch de référence (sans conteneur)."""

from __future__ import annotations

from types import SimpleNamespace

from eval.e4_night import changed_old_lines, first_cause_a1, gold_symbols
from eval.e4_report import mcnemar_exact, wilson

PATCH = """diff --git a/pkg/m.py b/pkg/m.py
--- a/pkg/m.py
+++ b/pkg/m.py
@@ -3,4 +3,4 @@ def f():
 def g():
-    return 0
+    return 1
     # fin
"""


def test_lignes_modifiees_cote_ancien() -> None:
    assert changed_old_lines(PATCH) == {"pkg/m.py": {4}}


def test_fonction_or_la_plus_interne() -> None:
    syms = {
        "a": SimpleNamespace(
            id="pkg/m.py::C", kind="class", file="pkg/m.py", start_line=1, end_line=9
        ),
        "b": SimpleNamespace(
            id="pkg/m.py::g", kind="function", file="pkg/m.py", start_line=3, end_line=5
        ),
        "c": SimpleNamespace(
            id="pkg/m.py::h", kind="function", file="pkg/m.py", start_line=6, end_line=8
        ),
    }
    assert gold_symbols(SimpleNamespace(symbols=syms), PATCH) == {"pkg/m.py::g"}


def test_wilson_et_mcnemar() -> None:
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and 0.27 < hi < 0.29
    assert mcnemar_exact(0, 0) == 1.0
    assert abs(mcnemar_exact(0, 6) - 0.03125) < 1e-9


def test_premiere_cause() -> None:
    assert first_cause_a1({"env_invalide": True}).startswith("environnement invalide")
    rec = {"a1": {"install_rc": 0, "reproduit": False}, "eval_a1": {"resolu": False}}
    assert first_cause_a1(rec).startswith("reproduction échouée")
    rec = {
        "a1": {"install_rc": 0, "reproduit": True, "patch_selectionne": None},
        "localisation": {"a1_candidats_disponibles": True, "a1_acc5_fichier": False},
        "eval_a1": {"resolu": False},
    }
    assert first_cause_a1(rec).startswith("localisation ratée")


def test_regle_ajustee() -> None:
    from eval.swe_harness import resolu_ajuste

    out = {"f2p_total": 2, "f2p_passent": 2, "p2p_echecs_tous": ["t::flaky"], "timed_out": False}
    assert resolu_ajuste(out, ["t::flaky"])
    assert not resolu_ajuste(out, [])
    assert not resolu_ajuste({**out, "f2p_passent": 1}, ["t::flaky"])


def test_noms_ignores_a_la_copie() -> None:
    from autodebug.podman_task import INVALID_WIN, SKIP_DIRS

    assert ".pytest_cache" in SKIP_DIRS
    assert INVALID_WIN.search("test_response.py::TestX")
    assert not INVALID_WIN.search("test_response.py")


def test_apply_patch_ajoute_le_saut_de_ligne_final() -> None:
    from autodebug.sandbox_podman import PodmanSandbox

    sent = {}

    class Fake(PodmanSandbox):
        def __init__(self) -> None:
            self._closed = False

        def _put(self, rel, data, *, absolute=False):
            sent["data"] = data

        def _sh(self, script):
            return script

    Fake().apply_patch("diff --git a/x b/x\n+y")
    assert sent["data"].endswith(b"\n")


# ---------- F4 : ensemble, agents, images, garde-fou disque ----------


def test_ensembles_de_nuit():
    from eval import e4_night

    assert set(e4_night.ENSEMBLES) == {"tuning", "dev_easy", "final", "ablation"}
    sets, out = e4_night.ENSEMBLES["dev_easy"]
    assert sets.name == "dev_easy.txt" and out.name == "dev_easy"
    assert e4_night.ENSEMBLES["tuning"][1].name == "tuning_a0_a1"  # comportement d'origine
    assert e4_night.KEEP_IMAGES_GO == 100 and e4_night.DISK_STOP_GO == 30


def test_rapport_dev_easy_sans_correctifs_de_tuning(monkeypatch, tmp_path):
    from eval import e4_report

    saved = (e4_report.SET_FILE, e4_report.CK, e4_report.OUT_MD, e4_report.CORRECTIFS)
    try:
        e4_report.configure("dev_easy")
        assert e4_report.SET_FILE.name == "dev_easy.txt" and e4_report.CORRECTIFS == []
        assert "ENSEMBLE DE DÉVELOPPEMENT" in e4_report.MENTION
    finally:
        e4_report.SET_FILE, e4_report.CK, e4_report.OUT_MD, e4_report.CORRECTIFS = saved


def test_dev_easy_est_fige():
    import hashlib

    from eval import e4_night

    path = e4_night.ENSEMBLES["dev_easy"][0]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == "034b01463c1a002afc791969dec91b76c49a9ade382b2721abe32cde69b0c293"


def test_une_configuration_f3_un_dossier_de_checkpoints():
    from eval import e4_night

    assert (
        e4_night.out_dir_for("dev_easy", "secours,fenetres").name == "dev_easy_f3_secours+fenetres"
    )
    assert e4_night.out_dir_for("dev_easy", "aucune").name == "dev_easy_f3_aucune"
    assert e4_night.out_dir_for("tuning", "toutes").name == "tuning_a0_a1"  # inchangé


def test_rapport_dev_easy_par_configuration():
    from eval import e4_report

    saved = (e4_report.SET_FILE, e4_report.CK, e4_report.OUT_MD, e4_report.OUT_JSON)
    try:
        e4_report.configure("dev_easy", "secours,fenetres")
        assert e4_report.CK.name == "dev_easy_f3_secours+fenetres"
        assert e4_report.OUT_MD.name == "dev_easy_f3_secours+fenetres.md"
        assert "secours,fenetres" in e4_report.TITRE
    finally:
        e4_report.SET_FILE, e4_report.CK, e4_report.OUT_MD, e4_report.OUT_JSON = saved


def test_ensembles_final_et_ablation():
    from eval import e4_night

    assert e4_night.ENSEMBLES["final"][0].name == "final.txt"
    assert e4_night.out_dir_for("final", "secours,fenetres").name == "final"
    assert e4_night.out_dir_for("ablation", "x", "bm25").name == "ablation30_loc_bm25"
    assert e4_night.out_dir_for("ablation", "x", "complete").name == "ablation30_loc_complete"


def test_rapports_final_et_ablation():
    from eval import e4_report

    saved = (
        e4_report.SET_FILE,
        e4_report.CK,
        e4_report.OUT_MD,
        e4_report.OUT_JSON,
        e4_report.MENTION,
    )
    try:
        e4_report.configure("final", "secours,fenetres")
        assert e4_report.CK.name == "final" and "ÉVALUATION FINALE" in e4_report.MENTION
        assert (
            "développement" not in e4_report.MENTION
        )  # le final n'est pas un ensemble de développement
        e4_report.configure("ablation", "secours,fenetres", "bm25")
        assert e4_report.CK.name == "ablation30_loc_bm25" and "30" in e4_report.MENTION
    finally:
        (
            e4_report.SET_FILE,
            e4_report.CK,
            e4_report.OUT_MD,
            e4_report.OUT_JSON,
            e4_report.MENTION,
        ) = saved
