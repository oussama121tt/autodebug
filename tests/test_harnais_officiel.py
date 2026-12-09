"""Harnais aligné sur SWE-bench-fork : seule ``install`` est rejouée dans l'image préconstruite."""

from __future__ import annotations

import pytest
from eval import swe_harness
from eval.swe_harness import MARQUE_INSTALL, SpecHarness, procedure_officielle

from autodebug.sandbox import ExecResult
from autodebug.task_spec import install_script

SPEC = {
    "packages": "requirements.txt",
    "reqs_path": ["requirements.txt"],
    "pip_packages": ["pytest pytest-cov"],
    "pre_install": ["apt-get update"],
    "install": "pip install -e .[dev]",
    "test_cmd": "pytest -rA",
}
REQS = "certifi @ file:///croot/certifi_1671487769961/work/certifi\nflit_core==3.9.0\n"


def test_ni_requirements_ni_paquets_ne_sont_reinstalles():
    script = install_script(procedure_officielle(SPEC), REQS)
    assert "requirements" not in script and "croot" not in script
    assert "pytest-cov" not in script and "apt-get" not in script
    assert "pip install -e .[dev]" in script


def test_isolation_de_build_retablie_et_echec_non_bloquant():
    spec = procedure_officielle(SPEC)
    install = spec["install"]
    assert install.startswith("unset PIP_NO_BUILD_ISOLATION; ( pip install -e .[dev] )")
    assert f'|| echo "{MARQUE_INSTALL} : rc=$?"' in install
    script = install_script(spec, REQS)
    # l'export (à 0 = isolation désactivée pour pip) est annulé avant la commande
    assert script.index("export PIP_NO_BUILD_ISOLATION=0") < script.index("unset PIP_NO_BUILD")


def test_le_reste_de_la_specification_est_conserve():
    spec = procedure_officielle(SPEC)
    assert spec["test_cmd"] == "pytest -rA" and SPEC["packages"] == "requirements.txt"
    assert procedure_officielle({"test_cmd": "pytest"})["install"] == ""


def bloc(path: str, entete: str = "index 1..2 100644") -> str:
    return (
        f"diff --git a/{path} b/{path}\n{entete}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-a\n+b\n"
    )


def test_fichiers_de_donnees_et_supprimes_ne_sont_pas_passes_a_pytest():
    patch = (
        bloc("tests/fixtures/account.json")
        + bloc("tests/settings.py")
        + bloc("tests/test_canvas.py")
        + bloc("tests/test_vieux.py", "deleted file mode 100644")
        + bloc("tests/data/cas.yaml")
        + bloc("tests/test_neuf.py", "new file mode 100644")
    )
    assert swe_harness.test_files(patch) == [
        "tests/settings.py",
        "tests/test_canvas.py",
        "tests/test_neuf.py",
    ]
    assert swe_harness.test_files("") == []


class FauxBac:
    """Bac à sable factice : installation rc 0, journal avec ou sans marque d'échec."""

    def __init__(self, journal: str) -> None:
        self.journal = journal

    def run_script(self, script, timeout_s=None):
        return ExecResult(0, "", "", timed_out=False)

    def shell(self, cmd, timeout_s=None):
        trouve = MARQUE_INSTALL in self.journal
        return ExecResult(0 if trouve else 1, self.journal if trouve else "", "", timed_out=False)


def test_echec_non_bloquant_signale_dans_le_diagnostic():
    task = {"instance_id": "x", "install_config": procedure_officielle(SPEC)}
    h = SpecHarness(FauxBac(f"ERROR: boom\n{MARQUE_INSTALL} : rc=1\n"), task)
    assert h.setup() == 0 and "boom" in h.install_note
    h = SpecHarness(FauxBac("Successfully installed\n"), task)
    assert h.setup() == 0 and h.install_note == ""


class FauxHarnais:
    def __init__(self, ref: dict, vide: dict) -> None:
        self.sorties = [ref, vide]

    def evaluate(self, patch):
        return self.sorties.pop(0)


def test_controle_reference_resolue_et_vide_non_resolu():
    from eval.e4_night import controle_environnement

    ref = {"resolu": True, "f2p_total": 1, "f2p_passent": 1, "p2p_echecs_tous": []}
    vide = {"resolu": False, "f2p_total": 1, "f2p_passent": 0, "p2p_echecs_tous": []}
    champs, exclus = controle_environnement(FauxHarnais(ref, vide), {"patch": "p"})
    assert champs["env_strict_valide"] and not champs["env_invalide"] and exclus == []
    # le patch vide passe tous les F2P : invalide
    champs, _ = controle_environnement(FauxHarnais(ref, ref), {"patch": "p"})
    assert champs["env_invalide"]
    # aucun statut : invalide, et la fin de sortie est conservée pour le diagnostic
    muet = {"resolu": False, "sortie_fin": "ERROR: usage"}
    champs, _ = controle_environnement(FauxHarnais(muet, muet), {"patch": "p"})
    assert champs["env_invalide"] and champs["controle"]["reference_sortie_fin"] == "ERROR: usage"


def sortie(passent: int, total: int = 2) -> dict:
    return {
        "resolu": passent == total,
        "f2p_total": total,
        "f2p_passent": passent,
        "p2p_echecs_tous": [],
    }


def test_valide_seulement_si_les_f2p_echouent_sans_patch_et_passent_avec_la_reference():
    from eval.e4_night import controle_environnement

    def invalide(ref: dict, vide: dict) -> bool:
        return controle_environnement(FauxHarnais(ref, vide), {"patch": "p"})[0]["env_invalide"]

    assert not invalide(sortie(2), sortie(0))
    assert not invalide(sortie(2), {"resolu": False})  # sans patch, aucun statut lu : échec
    assert invalide(sortie(1), sortie(0))  # la référence ne passe pas tous les F2P
    assert invalide({"resolu": False}, {"resolu": False})  # environnement cassé
    assert invalide(sortie(2), sortie(1))  # un F2P passe déjà sans patch
    assert invalide(sortie(2), sortie(2))


def test_ligne_leaderboard_image_sans_etiquette_et_installation_officielle():
    row = {
        "docker_image": "swerebench/sweb.eval.x86_64.a_1776_b-1:latest",
        "install_config": {"install": 'pip install -e ".[dev]"', "pip_packages": ["pytest"]},
    }
    task = swe_harness.rebench_to_task(row)
    assert task["docker_image"] == "swerebench/sweb.eval.x86_64.a_1776_b-1"
    assert task["install_config"]["pip_packages"] == [] and task["requirements"] is None
    assert 'pip install -e ".[dev]"' in task["install_config"]["install"]


@pytest.mark.skipif(not swe_harness.LEADERBOARD_PARQUETS, reason="data/raw non téléchargé")
def test_toutes_les_taches_des_ensembles_figes_sont_chargeables():
    """final et ablation viennent du leaderboard : le harnais doit les lire (25/11/2026)."""
    import pyarrow.parquet as pq

    paths = [swe_harness.PARQUET, *swe_harness.LEADERBOARD_PARQUETS, *swe_harness.LIVE_PARQUETS]
    connus = {i for p in paths for i in pq.read_table(p, columns=["instance_id"])[0].to_pylist()}
    sets = swe_harness.ROOT / "eval" / "sets"
    for nom in ("final", "ablation", "compare", "dev_easy", "tuning"):
        ids = (sets / f"{nom}.txt").read_text(encoding="utf-8").split()
        assert [i for i in ids if i not in connus] == [], nom


SORTIE = """PASSED tests/t.py::test_clip_filter_composite
PASSED tests/t.py::test_p[abc def]
XFAIL tests/t.py::test_connu
FAILED tests/t.py::test_clip_filter - AssertionError: a - b
FAILED tests/t.py::test_p[abc xyz] - ValueError
  ERROR ligne de journal indentée
"""


def test_un_test_en_echec_n_est_pas_sauve_par_un_voisin_qui_passe():
    status = swe_harness.parse_log_pytest(SORTIE)
    assert swe_harness.status_of(status, "tests/t.py::test_clip_filter") == "FAILED"
    assert swe_harness.status_of(status, "tests/t.py::test_clip") is None  # pas de préfixe
    # identifiant paramétré coupé à l'espace, comme dans le jeu : l'échec l'emporte
    assert swe_harness.status_of(status, "tests/t.py::test_p[abc") == "FAILED"
    out = swe_harness.evaluate_outcome(
        status, ["tests/t.py::test_clip_filter", "tests/t.py::absent"], ["tests/t.py::test_connu"]
    )
    assert out["f2p_passent"] == 0 and out["p2p_passent"] == 1 and not out["resolu"]
