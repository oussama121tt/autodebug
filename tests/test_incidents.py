"""Contexte fixé à 32k et reprises après incident (consignes du 25/11/2026)."""

from __future__ import annotations

import pytest
from eval import e4_night as e4


@pytest.fixture
def journal(monkeypatch):
    lignes: list[str] = []
    monkeypatch.setattr(e4, "log", lignes.append)
    monkeypatch.setattr(e4, "free_ram_mb", lambda: 200)  # RAM très basse
    monkeypatch.setattr(e4, "remove_container", lambda cl, name: None)
    return lignes


def serveur(monkeypatch, contextes):
    """llama_ctx renvoie successivement ``contextes`` ; la relance est enregistrée."""
    suite = list(contextes)
    monkeypatch.setattr(e4, "llama_ctx", lambda *a, **k: suite.pop(0) if suite else 32768)
    relances: list[int] = []
    monkeypatch.setattr(e4.Llama, "restart", lambda self, ctx: relances.append(ctx))
    return relances


def test_contexte_fixe_aucun_repli_en_16k_meme_sans_ram(monkeypatch, journal):
    monkeypatch.setattr(e4, "CTX_FIXE", 32768)
    relances = serveur(monkeypatch, [32768])
    assert e4.Llama().ensure() == {"ram_libre_mo": 200, "contexte": 32768}
    assert relances == [] and journal == []


@pytest.mark.parametrize("vu", [None, 16384])
def test_serveur_tombe_ou_en_16k_relance_en_32k_et_incident(monkeypatch, journal, vu):
    monkeypatch.setattr(e4, "CTX_FIXE", 32768)
    relances = serveur(monkeypatch, [vu, 32768])
    assert e4.Llama().ensure()["contexte"] == 32768
    assert relances == [32768] and "INCIDENT" in journal[0]


def test_agent_interrompu_relance_une_seule_fois(monkeypatch, journal):
    monkeypatch.setattr(e4, "CTX_FIXE", None)
    sorties = [{"rc_processus": 1}, {"rc_processus": 0}]
    monkeypatch.setattr(e4, "run_child", lambda *a: sorties.pop(0))

    class Faux:
        def ensure(self):
            return {"ram_libre_mo": 900, "contexte": 32768}

    res, _ = e4.lancer_agent("a1", "x", None, Faux(), None)
    assert res["reprise_apres_incident"] and "erreur_infra" not in res and sorties == []
    sorties.extend([{"rc_processus": 1}, {"rc_processus": 1}, {"rc_processus": 0}])
    res, _ = e4.lancer_agent("a1", "x", None, Faux(), None)
    assert "deux essais" in res["erreur_infra"] and len(sorties) == 1


def test_arret_par_budget_n_est_pas_un_incident(monkeypatch):
    monkeypatch.setattr(e4, "CTX_FIXE", None)
    assert e4.motif_incident("a1", {"rc_processus": 1, "arrete": "budget"}) is None


def test_erreur_de_tache_une_reprise_puis_marquee(journal):
    appels = []

    def calcul(echecs):
        appels.append(1)
        if len(appels) <= echecs:
            raise RuntimeError("podman pull")
        return {"instance_id": "x"}

    rec = e4.tache_avec_reprise(lambda: calcul(1), "x", pause_s=0)
    assert len(appels) == 2 and "podman pull" in rec["reprise_apres_incident"]
    appels.clear()
    rec = e4.tache_avec_reprise(lambda: calcul(5), "x", pause_s=0)
    assert len(appels) == 2 and rec["env_invalide"] and "podman pull" in rec["erreur_infra"]


def test_veille_ram_hysteresis():
    from scripts.veille_ram import action

    assert action(900, False) == "creer" and action(900, True) is None
    assert action(2000, True) is None and action(2000, False) is None
    assert action(3500, True) == "supprimer" and action(3500, False) is None
