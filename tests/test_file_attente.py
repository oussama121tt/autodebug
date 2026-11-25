"""File d'attente continue : passes dev_easy enchaînées sans arrêt horaire."""

from __future__ import annotations

from scripts import file_attente as fa


def test_passe_complete_seulement_si_toutes_les_taches_ont_un_checkpoint():
    ids = [f"t{i}" for i in range(40)]
    assert fa.complete(set(ids), ids)
    assert not fa.complete(set(ids[:39]), ids)


def test_configurations_et_dossiers_des_passes():
    assert fa.PASSE_1 == "secours,fenetres" and fa.PASSE_2 == "secours,fenetres,repro"
    assert fa.dossier(fa.PASSE_2).name == "dev_easy_f3_secours+fenetres+repro"
    assert len(fa.SET_DEV_EASY.read_text(encoding="utf-8").split()) == 40


def test_aucun_arret_horaire_dans_les_commandes(monkeypatch):
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(cmd)
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(fa.subprocess, "run", fake_run)
    fa.lancer("secours,fenetres,repro")
    cmd = seen[0]
    assert "--sans-arret" in cmd and "--stop-at" not in cmd and "secours,fenetres,repro" in cmd


def test_relance_par_reprise_puis_arret_apres_trois_essais(monkeypatch):
    monkeypatch.setattr(fa, "checkpoints", lambda config: set())
    appels = []
    monkeypatch.setattr(fa, "lancer", lambda config, **k: appels.append(config) or 0)
    monkeypatch.setattr(fa, "log", lambda msg: None)
    assert fa.jusqu_a_complet("x", ["t1"]) is False and len(appels) == fa.MAX_ESSAIS
