"""Vue « pipeline » (autodebug_entree) : événements -> 5 étapes, événements -> phrases.

Les deux rejeux enregistrés (tests/fixtures/pipeline_ui/*.events.jsonl) sont de vrais journaux
d'événements écrits par le pipeline gelé (rejeu de bug_units_kib et de bug_none_name, 10/12/2026).
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from autodebug.events import read_events
from autodebug.ui import system
from autodebug_entree import pipeline_runs
from autodebug_entree.pipeline_app import create_app
from autodebug_entree.pipeline_runs import PipelineRunManager, journaux, sessions
from autodebug_entree.pipeline_vue import (
    bandeau,
    etapes,
    largeur_score,
    ligne_erreur,
    nom_modele,
    phrases,
    reflexions,
    resume,
    synthese,
    vue,
)

FIX = Path(__file__).parent / "fixtures" / "pipeline_ui"
KIB = read_events(FIX / "rejeu_bug_units_kib.events.jsonl")
NONE = read_events(FIX / "rejeu_bug_none_name.events.jsonl")


def _e(liste, cle):
    return next(x for x in liste if x["cle"] == cle)


# ---------- événements -> étapes ----------


def test_cinq_etapes_dans_l_ordre():
    assert [x["cle"] for x in etapes(KIB)] == [
        "lire",
        "reproduire",
        "trouver",
        "expliquer",
        "corriger",
    ]
    assert [x["titre"] for x in etapes(KIB)] == [
        "Lire le code",
        "Reproduire le bug",
        "Trouver le code fautif",
        "Expliquer la cause",
        "Corriger et vérifier",
    ]


def test_rejeu_kib_toutes_les_etapes_terminees_avec_leur_resultat():
    liste = etapes(KIB)
    assert {x["etat"] for x in liste} == {"ok"}
    assert _e(liste, "lire")["resultat"]["fichiers"] == 3
    assert _e(liste, "lire")["resultat"]["symboles"] == 2
    rep = _e(liste, "reproduire")["resultat"]
    assert rep["ok"] and rep["juge_ok"] and rep["essai"] == 1 and rep["essais_max"] == 3
    assert "to_bytes(1) == 1024" in rep["code"]
    assert rep["erreur"] == "assert 1000 == 1024"
    top = _e(liste, "trouver")["resultat"]["candidats"]
    assert (top[0]["fichier"], top[0]["fonction"], top[0]["debut"], top[0]["fin"]) == (
        "pkg/sizes.py",
        "to_bytes",
        6,
        8,
    )
    assert len(top) <= 5
    exp = _e(liste, "expliquer")["resultat"]
    assert (exp["fichier"], exp["ligne"], exp["fonction"]) == ("pkg/sizes.py", 8, "to_bytes")
    assert exp["preuve"]["note"]
    cor = _e(liste, "corriger")["resultat"]
    assert cor["retenu"] == "greedy-t0" and cor["numero"] == 1 and cor["verifie"]
    assert cor["repro_passe"] and cor["regression_passe"]
    assert "-KIB = 1000" in cor["diff"][0] and "+KIB = 1024" in cor["diff"][0]


def test_durees_reprises_des_evenements_step_end():
    secondes = {}
    for ev in KIB:
        if ev["kind"] == "step_end":
            secondes[ev["step"]] = secondes.get(ev["step"], 0) + ev["seconds"]
    liste = etapes(KIB)
    assert _e(liste, "reproduire")["secondes"] == round(secondes["reproduce"], 1)
    attendu = round(secondes["generate_patches"] + secondes["validate"], 1)
    assert _e(liste, "corriger")["secondes"] == attendu


def test_rejeu_none_name_erreur_complete_pas_le_resume_tronque():
    rep = _e(etapes(NONE), "reproduire")["resultat"]
    assert rep["erreur"] == "AttributeError: 'NoneType' object has no attribute 'strip'"
    assert _e(etapes(NONE), "expliquer")["resultat"]["fonction"] == "normalize_name"


def test_etapes_au_fil_de_l_eau():
    """Journal coupé au milieu : étapes passées finies, une en cours, les suivantes en attente."""
    coupe = next(i for i, ev in enumerate(KIB) if ev.get("kind") == "localize_result")
    liste = etapes(KIB[:coupe])
    assert [x["etat"] for x in liste] == ["ok", "ok", "en_cours", "attente", "attente"]
    assert _e(liste, "trouver")["en_cours_depuis"]
    assert _e(liste, "trouver")["resultat"] is None
    assert synthese(KIB[:coupe], liste) is None
    assert etapes(KIB[:1])[0]["etat"] == "attente"


def test_synthese_de_fin():
    s = vue(KIB)["synthese"]
    assert s["texte"].startswith(
        "Bug reproduit · cause trouvée dans to_bytes · correctif vérifié · "
    )
    assert s["texte"].endswith(" s") and s["ok"]


def _ev(seq, kind, **data):
    return {"seq": seq, "ts": f"2026-12-10T10:00:{seq:02d}.000", "kind": kind, **data}


def test_reproduction_ratee_puis_abandon():
    evs = [
        _ev(1, "run_start"),
        _ev(2, "step_start", step="reproduce"),
        _ev(3, "repro_attempt", attempt=1, ok=False, rejet="llm", raison="json"),
        _ev(
            4,
            "repro_attempt",
            attempt=2,
            ok=False,
            rejet="echec_non_valide",
            raison="erreur d'import",
            code="import x",
            output="E   ImportError: x",
        ),
        _ev(
            5,
            "repro_attempt",
            attempt=3,
            ok=False,
            rejet="juge",
            raison="hors sujet",
            code="assert 1",
            output="",
        ),
        _ev(6, "repro_result", ok=False, detail="aucun test valide après 3 essais"),
        _ev(7, "step_end", step="reproduce", seconds=3.0),
        _ev(8, "run_end", status="abandonne"),
    ]
    liste = etapes(evs)
    assert _e(liste, "reproduire")["etat"] == "echec"
    assert not _e(liste, "reproduire")["resultat"]["ok"]
    assert [x["etat"] for x in liste[2:]] == ["non_lancee"] * 3
    assert synthese(evs, liste)["texte"].startswith(
        "Bug non reproduit · cause non trouvée · aucun correctif retenu"
    )
    textes = [p["texte"] for p in phrases(evs)]
    assert "Ma réponse n'était pas un JSON valide : je réessaie" in textes
    assert "J'écris un nouveau test (essai 2/3)" in textes
    assert "Le test échoue pour une mauvaise raison (erreur d'import) : je réessaie" in textes
    assert "Le juge rejette le test : hors sujet" in textes  # 3e essai : pas de « je réessaie »


def test_correctif_rejete_puis_aucun_retenu():
    evs = [
        _ev(1, "run_start"),
        _ev(2, "step_start", step="generate_patches"),
        _ev(
            3,
            "patches",
            round=1,
            patches=[{"name": "a-t0", "edits": []}, {"name": "b-t0", "edits": []}],
        ),
        _ev(4, "step_end", step="generate_patches", seconds=1.0),
        _ev(5, "step_start", step="validate"),
        _ev(
            6,
            "validation",
            name="a-t0",
            applied=True,
            passes_repro=True,
            passes_regression=False,
            tests=["tests/test_a.py", "tests/test_b.py"],
        ),
        _ev(
            7,
            "validation",
            name="b-t0",
            applied=False,
            passes_repro=False,
            passes_regression=False,
            tests=[],
        ),
        _ev(8, "step_end", step="validate", seconds=2.0),
        _ev(9, "run_end", status="abandonne"),
    ]
    textes = [p["texte"] for p in phrases(evs)]
    assert "Correctif 1 rejeté : des tests existants échouent" in textes
    assert "Correctif 2 rejeté : il ne s'applique pas au code" in textes
    cor = _e(etapes(evs), "corriger")
    assert cor["etat"] == "echec" and cor["resultat"]["retenu"] is None
    assert cor["resultat"]["nb_correctifs"] == 2 and not cor["resultat"]["verifie"]


def test_arret_en_cours_d_etape():
    evs = [
        _ev(1, "run_start"),
        _ev(2, "step_start", step="explain"),
        _ev(3, "stop_requested"),
        _ev(4, "run_end", status="arrete"),
    ]
    assert _e(etapes(evs), "expliquer")["etat"] == "echec"
    assert synthese(evs, etapes(evs))["texte"].startswith("Analyse arrêtée")


def test_ligne_erreur():
    assert ligne_erreur("E   ValueError: x\nFAILED t.py::t - Val...") == "ValueError: x"
    assert ligne_erreur("FAILED t.py::t - assert 1 == 2\nE   assert 1 == 2") == "assert 1 == 2"
    assert ligne_erreur("") is None
    assert ligne_erreur("rien") is None


# ---------- événements -> phrases ----------


def test_phrases_du_rejeu_kib():
    ph = phrases(KIB)
    textes = [p["texte"] for p in ph]
    assert textes == [
        "Je lis la description du bug",
        "Je lis le code du dépôt",
        "J'ai lu 3 fichiers (2 fonctions et classes)",
        "J'écris un test qui reproduit le bug (essai 1/3)",
        "Le test échoue comme prévu (échec sur une assertion)",
        "Le juge confirme le test",
        "Je cherche le code fautif",
        "to_bytes désignée par 2 indices : classée n° 1",
        "Je demande au modèle d'expliquer la cause",
        "Cause trouvée dans to_bytes (pkg/sizes.py:8)",
        "J'écris des correctifs",
        "J'ai écrit 2 correctifs",
        "J'applique chaque correctif et je lance les tests",
        "Correctif 1 : tous les tests passent",
        "Correctif 2 : tous les tests passent",
        "Correctif 1 retenu : tous les tests passent",
        "Analyse finie (terminée)",
    ]
    assert all(p["heure"] and len(p["heure"]) == 8 for p in ph)


def test_chaque_phrase_vient_d_un_evenement_reel():
    for evs in (KIB, NONE):
        par_seq = {ev["seq"]: ev for ev in evs}
        for p in phrases(evs):
            assert p["ts"] == par_seq[p["seq"]]["ts"]  # même heure que l'événement source


def test_phrase_trois_indices_none_name():
    assert "display_label désignée par 3 indices : classée n° 1" in [
        p["texte"] for p in phrases(NONE)
    ]


def test_phrases_ignorent_les_evenements_inconnus():
    assert phrases([_ev(1, "inconnu", x=1)]) == []


# ---------- rejeu : découpage des journaux ----------


def _rec(ts, node="reproduce"):
    return json.dumps({"ts": ts, "node": node, "ok": True, "response": "{}"})


def test_sessions_separent_les_analyses_mises_bout_a_bout():
    lignes = [
        _rec("2026-12-09T10:00:00"),
        _rec("2026-12-09T10:00:30", "explain"),
        _rec("2026-12-09T14:00:00"),
        _rec("2026-12-09T14:01:00", "explain"),
        "",
    ]
    assert [len(s) for s in sessions(lignes)] == [2, 2]


def test_journaux_listent_chaque_analyse(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "e2e_bug_x.jsonl").write_text(
        "\n".join([_rec("2026-12-01T10:00:00"), _rec("2026-12-09T10:00:00")]) + "\n",
        encoding="utf-8",
    )
    run = tmp_path / "runs" / "r1"
    run.mkdir(parents=True)
    (run / "meta.json").write_text(json.dumps({"case": "bug_x"}), encoding="utf-8")
    (run / "llm.jsonl").write_text(_rec("2026-12-05T10:00:00") + "\n", encoding="utf-8")
    rejeu = tmp_path / "runs" / "r2"
    rejeu.mkdir()
    (rejeu / "meta.json").write_text(json.dumps({"case": "bug_x", "mode": "rejeu"}), "utf-8")
    (rejeu / "llm.jsonl").write_text(_rec("2026-12-06T10:00:00") + "\n", encoding="utf-8")
    js = journaux("bug_x", runs_root=tmp_path / "runs", logs_dir=logs)
    assert [j["quand"].day for j in js] == [9, 5, 1]
    assert all(len(j["lignes"]) == 1 for j in js)


def test_rejeu_reel_bug_units_kib(tmp_path):
    """Plan B de la démo : le pipeline gelé rejoue une analyse enregistrée, sans LLM."""
    lignes = (FIX / "bug_units_kib.llm.jsonl").read_text(encoding="utf-8").splitlines()
    mgr = PipelineRunManager(root=tmp_path / "runs")
    run, err = mgr.start_replay("bug_units_kib", lignes, "fixture")
    assert run is not None, err
    run.thread.join(timeout=240)
    v = vue(read_events(run.events_path))
    assert v["fini"] and v["statut"] == "termine"
    assert [x["etat"] for x in v["etapes"]] == ["ok"] * 5
    assert v["synthese"]["ok"]
    assert json.loads((run.dir / "meta.json").read_text(encoding="utf-8"))["mode"] == "rejeu"


# ---------- application ----------


def _client(tmp_path, monkeypatch, llm_ok=False, **kw):
    probe = lambda: system.Probe(llm_ok, "test", {"model": "Qwen3.5-9B-Q4_K_M.gguf"})  # noqa: E731
    mgr = PipelineRunManager(root=tmp_path / "runs", **kw)
    return TestClient(create_app(manager=mgr, llm_probe=probe), base_url="http://127.0.0.1"), mgr


def test_accueil_propose_bug_jouet_dossier_local_et_rejeu(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch)
    html = client.get("/").text
    for mot in ("Bug jouet", "Dossier local", "Rejeu", "bug_units_kib", "modèle hors ligne"):
        assert mot in html
    assert "GitHub" not in html


def test_direct_refuse_sans_modele(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch, llm_ok=False)
    r = client.post(
        "/api/lancer",
        json={"source": "toy", "mode": "direct", "case": "bug_units_kib", "issue": "x"},
    )
    assert "ne répond pas" in r.json()["erreur"]


def test_rejeu_lance_depuis_l_interface(tmp_path, monkeypatch):
    lignes = (FIX / "bug_units_kib.llm.jsonl").read_text(encoding="utf-8").splitlines()
    monkeypatch.setattr(
        pipeline_runs,
        "journaux",
        lambda case, **_: [{"cle": "k", "origine": "fixture", "lignes": lignes, "libelle": "f"}],
    )
    import autodebug_entree.pipeline_app as pa

    monkeypatch.setattr(pa, "journaux", pipeline_runs.journaux)
    vus = []

    def faux_worker(run, case_dir, journal, emitter):
        vus.append(journal.read_text(encoding="utf-8").splitlines())
        for ev in KIB[1:]:
            emitter(ev["kind"], **{k: v for k, v in ev.items() if k not in {"seq", "ts", "kind"}})

    client, mgr = _client(tmp_path, monkeypatch, replay_worker=faux_worker)
    r = client.post(
        "/api/lancer",
        json={"source": "toy", "mode": "rejeu", "case": "bug_units_kib", "journal": "k"},
    ).json()
    assert r["url"].startswith("/analyse/")
    mgr.runs[r["id"]].thread.join(timeout=10)
    assert vus == [lignes]
    v = client.get(f"/api/analyse/{r['id']}").json()
    assert v["fini"] and len(v["phrases"]) == len(phrases(KIB))
    page = client.get(r["url"]).text
    assert "Reproduire le bug" in page and "Ce que fait l" in page and "fixture" in page


def test_analyse_inconnue(tmp_path, monkeypatch):
    client, _ = _client(tmp_path, monkeypatch)
    assert client.get("/api/analyse/..%2Fetc").status_code == 404
    assert client.get("/analyse/inconnue").status_code == 404


# ---------- v3 : règles de données ----------


def test_nom_du_modele_lu_sur_le_fichier_servi():
    assert nom_modele(r"C:\x\Qwen3.5-9B-Q4_K_M.gguf") == ("Qwen3.5-9B", "Q4_K_M")
    assert nom_modele("/m/qwen2.5-coder-1.5b.gguf") == ("qwen2.5-coder", "1.5b")
    assert nom_modele(None) == (None, None)


def test_bandeau_rejeu_hors_ligne_en_ligne():
    assert bandeau({"mode": "rejeu"}, True, "Qwen3.5-9B-Q4_K_M.gguf") == {
        "etat": "rejeu",
        "texte": "Rejeu enregistré (sans LLM)",
    }
    assert bandeau({}, False, None)["etat"] == "hors_ligne"
    assert bandeau(None, False, None)["texte"] == "modèle hors ligne"
    ok = bandeau(None, True, "Qwen3.5-9B-Q4_K_M.gguf")
    assert (ok["etat"], ok["nom"], ok["quantification"]) == ("ok", "Qwen3.5-9B", "Q4_K_M")


def test_reflexion_mesuree_entre_evenements_et_jamais_en_rejeu():
    evs = [
        _ev(1, "step_start", step="explain"),
        _ev(5, "explain_result", cause={"symbol": "f", "file": "a.py", "line": 1}),
        _ev(6, "step_start", step="generate_patches"),
        _ev(6, "patches", round=1, patches=[]),  # même horodatage : rien de mesurable
    ]
    assert reflexions(evs) == {5: 4.0}
    assert reflexions(evs, rejeu=True) == {}
    ph = vue(evs)["phrases"]
    assert [p.get("reflexion_s") for p in ph if p["seq"] == 5] == [4.0]
    assert all("reflexion_s" not in p for p in vue(evs, rejeu=True)["phrases"])


def test_rejeu_enregistre_sans_bloc_de_reflexion():
    assert all("reflexion_s" not in p for p in vue(KIB, rejeu=True)["phrases"])


def test_barres_de_score_depuis_le_score_rrf():
    cands = [{"score": 0.032787}, {"score": 0.016129}]
    assert largeur_score(0.032787, cands) == 100
    assert largeur_score(0.016129, cands) == 49
    assert largeur_score(None, cands) is None
    assert largeur_score(0.03, [{"score": 0.03}, {"score": None}]) is None
    top = _e(etapes(KIB), "trouver")["resultat"]["candidats"]
    assert top[0]["largeur"] == 100 and 0 < top[1]["largeur"] < 100


def test_phrases_au_passe_avec_les_vrais_noms():
    liste = vue(KIB, modele="Qwen3.5-9B")["etapes"]

    def texte(cle):
        return "".join(s for s, _ in _e(liste, cle)["resume"]["phrase"])

    assert texte("lire") == "3 fichiers et 2 fonctions et classes lus."
    assert texte("reproduire") == "Bug reproduit : le test échoue comme prévu."
    assert texte("trouver") == "Code suspect n° 1 : to_bytes (pkg/sizes.py, lignes 6\u20138)."
    assert texte("expliquer") == "Cause trouvée dans to_bytes (pkg/sizes.py, ligne 8)."
    assert texte("corriger") == "Correctif vérifié : tous les tests passent."
    assert _e(liste, "expliquer")["resume"]["auteur"] == "Explication écrite par Qwen3.5-9B"


def test_chiffres_cles_seulement_ceux_des_evenements():
    liste = vue(KIB)["etapes"]
    cor = _e(liste, "corriger")["resume"]["chiffres"]
    assert cor == [["1", "retenu sur 2"], ["✓", "reproduction"], ["✓", "tests existants"]]
    assert ["1/3", "essai"] in _e(liste, "reproduire")["resume"]["chiffres"]
    assert _e(liste, "trouver")["resume"]["chiffres"] == [["n° 1", "sur 2"], ["2/3", "indices"]]
    tous = [c for e in liste for c in (e["resume"] or {}).get("chiffres", [])]
    assert not any("/" in v and "tests" in lib for v, lib in tous)  # jamais de « N/N tests »


def test_etape_non_finie_sans_resume():
    coupe = next(i for i, ev in enumerate(KIB) if ev.get("kind") == "localize_result")
    liste = vue(KIB[:coupe])["etapes"]
    assert _e(liste, "trouver")["resume"] is None
    assert _e(liste, "reproduire")["resume"] is not None
    v = vue(KIB[:coupe])
    assert v["etape_courante"] == 2 and v["progression"] == 40


def test_auteur_en_rejeu_et_sans_modele_connu():
    rep = _e(vue(KIB, rejeu=True)["etapes"], "reproduire")["resume"]["auteur"]
    assert (
        rep
        == "Test écrit par le modèle · réponse rejouée depuis l'enregistrement · validé par le juge"
    )
    assert resume({"cle": "lire", "etat": "attente", "resultat": None}) is None


def test_direct_enregistre_le_nom_du_modele_lu_sur_llama_server(tmp_path, monkeypatch):
    def faux_worker(run, case_dir, model, emitter):
        for ev in KIB[1:]:
            emitter(ev["kind"], **{k: v for k, v in ev.items() if k not in {"seq", "ts", "kind"}})

    client, mgr = _client(tmp_path, monkeypatch, llm_ok=True, worker=faux_worker)
    assert "Qwen3.5-9B" in client.get("/").text
    r = client.post(
        "/api/lancer",
        json={"source": "toy", "mode": "direct", "case": "bug_units_kib", "issue": "x"},
    ).json()
    mgr.runs[r["id"]].thread.join(timeout=10)
    d = mgr.root / r["id"]
    assert json.loads((d / "vue_meta.json").read_text(encoding="utf-8")) == {"modele": "Qwen3.5-9B"}
    v = client.get(f"/api/analyse/{r['id']}").json()
    assert not v["rejeu"] and v["modele"] == "Qwen3.5-9B"
    assert _e(v["etapes"], "corriger")["resume"]["auteur"] == "Correctifs écrits par Qwen3.5-9B"
    page = client.get(r["url"]).text
    assert "Analyse en direct" in page and "Qwen3.5-9B" in page


def test_page_de_rejeu_bandeau_gris(tmp_path, monkeypatch):
    d = tmp_path / "runs" / "20261210-000000-rejeu-bug_units_kib"
    d.mkdir(parents=True)
    (d / "meta.json").write_text(
        json.dumps({"case": "bug_units_kib", "mode": "rejeu", "journal": "j"}), encoding="utf-8"
    )
    (d / "events.jsonl").write_text(
        (FIX / "rejeu_bug_units_kib.events.jsonl").read_text(encoding="utf-8"), encoding="utf-8"
    )
    client, _ = _client(tmp_path, monkeypatch, llm_ok=True)
    page = client.get(f"/analyse/{d.name}").text
    assert 'data-etat="rejeu"' in page and "Rejeu enregistré" in page
    assert "Qwen3.5-9B" not in page  # en rejeu, pas le modèle servi actuellement
    v = client.get(f"/api/analyse/{d.name}").json()
    assert v["rejeu"] and all("reflexion_s" not in p for p in v["phrases"])
