"""Complément à la règle de choix : sensibilité sur les tâches en 32k dans les deux passes."""

from __future__ import annotations

from eval import choisir_configuration as cc


def rec(contexte: int | None) -> dict:
    return {"llm_a1": {"contexte": contexte}} if contexte else {}


def test_sensibilite_garde_les_taches_en_32k_dans_les_deux_passes():
    a = {"t1": rec(32768), "t2": rec(32768), "t3": rec(None), "t4": rec(32768)}
    b = {"t1": rec(32768), "t2": rec(16384), "t3": rec(32768)}
    fa, fb = cc.en_contexte_plein(a, b)
    assert list(fa) == ["t1"] and list(fb) == ["t1"]


def test_accord_garde_la_configuration_divergence_prend_la_plus_simple():
    b = {"configuration_choisie": cc.CONFIG_B, "critere_decisif": "critère 2"}
    a = {"configuration_choisie": cc.CONFIG_A, "critere_decisif": "critère 1"}
    accord = cc.trancher(b, dict(b))
    assert accord["configuration_choisie"] == cc.CONFIG_B and accord["accord"]
    for principale, sensibilite in ((b, a), (a, b)):
        out = cc.trancher(principale, sensibilite)
        assert out["configuration_choisie"] == cc.CONFIG_A and not out["accord"]
        assert "divergentes" in out["critere_decisif"]
