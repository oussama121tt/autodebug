"""File d'attente continue : dev_easy, gel, évaluation finale, ablation (sans arrêt horaire)."""

from __future__ import annotations

import json

from scripts import file_attente as fa


def test_passe_complete_seulement_si_toutes_les_taches_ont_un_checkpoint():
    ids = [f"t{i}" for i in range(40)]
    assert fa.complete(set(ids), ids)
    assert not fa.complete(set(ids[:39]), ids)


def test_configurations_et_dossiers_des_passes():
    assert fa.PASSE_1 == "secours,fenetres" and fa.PASSE_2 == "secours,fenetres,repro"
    assert fa.dossier(fa.PASSE_2).name == "dev_easy_f3_secours+fenetres+repro"
    assert fa.dossier("c", "final").name == "final"
    assert fa.dossier("c", "ablation", "bm25").name == "ablation30_loc_bm25"
    assert len(fa.lire_ids(fa.SET_DEV_EASY)) == 40


def test_aucun_arret_horaire_dans_les_commandes(monkeypatch):
    seen = []
    monkeypatch.setattr(fa, "executer", lambda cmd: seen.append(cmd) or 0)
    fa.lancer("secours,fenetres,repro")
    cmd = seen[0]
    assert "--sans-arret" in cmd and "--stop-at" not in cmd and "secours,fenetres,repro" in cmd


def test_relance_par_reprise_puis_arret_apres_trois_essais(monkeypatch):
    monkeypatch.setattr(fa, "checkpoints", lambda *a, **k: set())
    appels = []
    monkeypatch.setattr(fa, "lancer", lambda config, *a, **k: appels.append(config) or 0)
    monkeypatch.setattr(fa, "log", lambda msg: None)
    assert fa.jusqu_a_complet("x", ["t1"]) is False and len(appels) == fa.MAX_ESSAIS


def test_hash_des_ensembles_figes_conformes():
    assert fa.hash_ensembles_ok() == []  # les 6 ensembles du dépôt sont intacts
    assert set(fa.HASH_ENSEMBLES) == {
        "tuning.txt", "final.txt", "compare.txt", "ablation.txt", "loc200.txt", "synth60.txt",
    }  # fmt: skip


# ---------- enchaînement choix -> barrières -> gel -> final -> ablation ----------


def preparer(monkeypatch, tmp_path, *, barrieres=(), gel_rc=0, config="secours,fenetres"):
    """Remplace tout effet de bord ; renvoie la liste des commandes et lancements observés."""
    choix = tmp_path / "choix.json"
    choix.write_text(
        json.dumps({"configuration_choisie": config, "critere_decisif": "critère 1"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(fa, "CHOIX", choix)
    monkeypatch.setattr(fa, "log", lambda msg: None)
    vu: dict[str, list] = {"cmds": [], "lancements": []}

    def executer(cmd):
        vu["cmds"].append(cmd)
        return gel_rc if "scripts.freeze_agent" in cmd else 0

    monkeypatch.setattr(fa, "executer", executer)
    monkeypatch.setattr(fa, "barrieres", lambda: list(barrieres))
    monkeypatch.setattr(fa, "gel_deja_fait", lambda config: False)

    def jusqu(config, expected, ensemble="dev_easy", agents="a1", extra=(), loc="complete"):
        vu["lancements"].append((config, ensemble, agents, tuple(extra), loc, len(expected)))
        return True

    monkeypatch.setattr(fa, "jusqu_a_complet", jusqu)
    return vu


def test_chaine_complete_gel_puis_final_puis_ablation(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path)
    assert fa.etape_gel_et_evaluations() == 0
    gel = next(i for i, c in enumerate(vu["cmds"]) if "scripts.freeze_agent" in c)
    choix = next(i for i, c in enumerate(vu["cmds"]) if "eval.choisir_configuration" in c)
    assert choix < gel  # le gel suit le choix
    final, abl_complete, abl_bm25 = vu["lancements"]
    assert final == ("secours,fenetres", "final", "a1,a0",
                     ("--toujours-supprimer-images", "--ctx-fixe", "32768"),
                     "complete", 80)  # fmt: skip
    assert all("--ctx-fixe" in x[3] for x in vu["lancements"])
    assert abl_complete[1] == "ablation" and abl_complete[4] == "complete" and abl_complete[5] == 30
    assert abl_bm25[4] == "bm25" and "--loc" in abl_bm25[3] and "bm25" in abl_bm25[3]
    assert all("--stop-at" not in str(x) for x in vu["lancements"])


def test_la_configuration_choisie_est_celle_qui_est_gelee_et_evaluee(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path, config="secours,fenetres,repro")
    assert fa.etape_gel_et_evaluations() == 0
    assert {c for c, *_ in vu["lancements"]} == {"secours,fenetres,repro"}


def test_pas_de_gel_ni_de_final_si_une_barriere_echoue(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path, barrieres=["pytest"])
    assert fa.etape_gel_et_evaluations() == 1
    assert vu["lancements"] == [] and not any("freeze_agent" in c for c in vu["cmds"])


def test_pas_de_final_si_le_gel_echoue(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path, gel_rc=2)
    assert fa.etape_gel_et_evaluations() == 1 and vu["lancements"] == []


def test_images_dev_easy_nettoyees_entre_le_gel_et_le_final(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path)
    assert fa.etape_gel_et_evaluations() == 0
    noms = [" ".join(c) for c in vu["cmds"]]
    gel = next(i for i, c in enumerate(noms) if "scripts.freeze_agent" in c)
    menage = next(i for i, c in enumerate(noms) if "scripts.nettoyer_images dev_easy" in c)
    assert gel < menage


def test_reprise_apres_le_gel_sans_le_refaire(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path)
    monkeypatch.setattr(fa, "gel_deja_fait", lambda config: True)
    assert fa.etape_gel_et_evaluations() == 0
    assert not any("scripts.freeze_agent" in c for c in vu["cmds"])
    assert [x[1] for x in vu["lancements"]] == ["final", "ablation", "ablation"]


def test_nettoyage_ignore_les_images_absentes():
    from scripts.nettoyer_images import supprimer

    class Images:
        def __init__(self):
            self.presentes = {"a:latest"}

        def get(self, nom):
            if nom not in self.presentes:
                raise KeyError(nom)

        def remove(self, nom, force=False):
            self.presentes.discard(nom)

    class Client:
        images = Images()

    assert supprimer(Client(), ["a:latest", "b:latest"]) == (1, [])


def test_final_incomplet_n_empeche_pas_l_ablation(monkeypatch, tmp_path):
    vu = preparer(monkeypatch, tmp_path)
    reel = fa.jusqu_a_complet

    def jusqu(config, expected, ensemble="dev_easy", *a, **k):
        reel(config, expected, ensemble, *a, **k)
        return ensemble != "final"

    monkeypatch.setattr(fa, "jusqu_a_complet", jusqu)
    assert fa.etape_gel_et_evaluations() == 1
    assert [x[1] for x in vu["lancements"]] == ["final", "ablation", "ablation"]
