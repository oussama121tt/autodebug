"""Gel de l'agent : règle de choix, manifeste, garde-fou (échoue si un fichier gelé change)."""

from __future__ import annotations

import json

from eval import choisir_configuration as cc
from scripts import freeze_agent as fz

A, B = cc.CONFIG_A, cc.CONFIG_B


def comp(resolu_a, resolu_b, repro_a, repro_b, a_seul=0, b_seul=0):
    def mesure(ka, kb, sa=0, sb=0):
        return {"A": {"k": ka, "n": 10}, "B": {"k": kb, "n": 10}, "A_seul": sa,
                "B_seul": sb, "mcnemar_p_exact": 1.0}  # fmt: skip

    return {"paires": 10, "mesures": {
        "resolu_strict": mesure(resolu_a, resolu_b, a_seul, b_seul),
        "reproduction": mesure(repro_a, repro_b),
    }}  # fmt: skip


# ---------- règle de choix ----------


def test_critere_1_plus_de_taches_resolues():
    assert (
        cc.decider(comp(2, 3, 9, 1))["configuration_choisie"] == B
    )  # résolues avant reproductions
    assert cc.decider(comp(3, 2, 1, 9))["configuration_choisie"] == A
    assert "critère 1" in cc.decider(comp(2, 3, 5, 5))["critere_decisif"]


def test_critere_2_reproductions_a_egalite_de_resolues():
    out = cc.decider(comp(1, 1, 4, 6))
    assert out["configuration_choisie"] == B and "critère 2" in out["critere_decisif"]
    assert cc.decider(comp(0, 0, 7, 3))["configuration_choisie"] == A


def test_egalite_complete_secours_fenetres_la_plus_simple():
    out = cc.decider(comp(0, 0, 5, 5))
    assert out["configuration_choisie"] == A and "simple" in out["critere_decisif"]


def test_mcnemar_rapporte_mais_ne_decide_pas():
    out = cc.decider(comp(2, 3, 5, 5, a_seul=0, b_seul=1))
    assert out["mcnemar_resolu_strict"]["decide"] is False and out["configuration_choisie"] == B
    # aucune différence « significative » nécessaire : 1 tâche de plus suffit (critère 1)


# ---------- manifeste ----------


def test_manifeste_hashes_prompts_et_src():
    m = fz.build_manifest("secours,fenetres", "critère 1")
    assert m["configuration"] == "secours,fenetres" and m["exceptions"] == []
    assert "prompts/reproduce.md" in m["prompts"] and "prompts/generate_patches.md" in m["prompts"]
    assert "src/autodebug/pipeline.py" in m["src_autodebug"]
    assert all("__pycache__" not in f for f in m["src_autodebug"])
    assert all(len(h) == 64 for h in m["prompts"].values())


def test_verifier_detecte_modification_ajout_suppression(tmp_path):
    (tmp_path / "prompts").mkdir()
    (tmp_path / "src" / "autodebug").mkdir(parents=True)
    (tmp_path / "prompts" / "a.md").write_text("v1", encoding="utf-8")
    (tmp_path / "src" / "autodebug" / "m.py").write_text("x = 1\n", encoding="utf-8")
    manifest = fz.build_manifest("c", "r", root=tmp_path)
    assert fz.verifier(manifest, root=tmp_path) == []
    (tmp_path / "prompts" / "a.md").write_text("v2", encoding="utf-8")
    (tmp_path / "src" / "autodebug" / "nouveau.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "autodebug" / "m.py").unlink()
    ecarts = fz.verifier(manifest, root=tmp_path)
    assert "modifié : prompts/a.md" in ecarts
    assert "ajouté : src/autodebug/nouveau.py" in ecarts
    assert "supprimé : src/autodebug/m.py" in ecarts


# ---------- garde-fou du dépôt réel ----------


def test_agent_gele_intact():
    """Après le gel (docs/gel_agent.json), aucun fichier de prompts/ ni src/autodebug/ ne change.

    Exception : un bug d'infrastructure documenté met le manifeste à jour (champ ``exceptions``,
    avec la raison). Jamais un réglage.
    """
    if not fz.MANIFEST.exists():
        return  # pas encore gelé
    manifest = json.loads(fz.MANIFEST.read_text(encoding="utf-8"))
    ecarts = fz.verifier(manifest)
    assert not ecarts, (
        "L'agent est gelé (tag gel-agent). Écarts : " + "; ".join(ecarts[:10]) + ". Seul un bug "
        "d'infrastructure documenté peut les justifier : mettre à jour docs/gel_agent.json et "
        "ajouter une entrée « exceptions » avec la raison."
    )
