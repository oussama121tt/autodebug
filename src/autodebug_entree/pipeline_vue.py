"""Vue « pipeline » : transforme le journal d'événements d'une analyse en 5 étapes et en phrases.

Source unique : les événements que le pipeline gelé écrit lui-même (``events.jsonl``, émis par
``autodebug.events.EventEmitter``), c'est-à-dire le flux de l'écran « Analyse en direct ». Rien
n'est inventé : chaque ligne affichée et chaque phrase de « Ce que fait l'agent » est dérivée d'un
événement réel ; quand une information n'est pas dans le journal, elle n'est pas affichée.

Ce module est pur (aucune entrée/sortie) : ``vue(events)`` renvoie un dictionnaire sérialisable
en JSON, rendu tel quel par ``ui/static/js/pipeline.js``.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from autodebug.graph import MAX_REPRO_ATTEMPTS
from autodebug.pipeline import REPRO_TRIES

# Les 5 étapes affichées et les étapes du pipeline (step_start / step_end) qu'elles couvrent.
ETAPES: list[tuple[str, str, tuple[str, ...]]] = [
    ("lire", "Lire le code", ("ingest", "index")),
    ("reproduire", "Reproduire le bug", ("reproduce",)),
    ("trouver", "Trouver le code fautif", ("localize",)),
    ("expliquer", "Expliquer la cause", ("explain",)),
    ("corriger", "Corriger et vérifier", ("generate_patches", "validate")),
]
PIPE_VERS_ETAPE = {p: cle for cle, _, pipes in ETAPES for p in pipes}
FIN_EN_ECHEC = {"abandonne", "arrete", "erreur"}
VERIFIE = "vérifié par reproduction"

_INDEX_RE = re.compile(r"index: (\d+) fichiers, (\d+) symboles")


def _heure(ts: str | None) -> str:
    return ts[11:19] if ts and len(ts) >= 19 else ""


def _secondes_entre(debut: str | None, fin: str | None) -> float | None:
    try:
        return round(
            (datetime.fromisoformat(fin) - datetime.fromisoformat(debut)).total_seconds(), 1
        )  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def ligne_erreur(sortie: str | None) -> str | None:
    """L'erreur obtenue, sur une ligne, tirée de la sortie pytest (rien si introuvable)."""
    if not sortie:
        return None
    lignes_e = [x[1:].strip() for x in sortie.splitlines() if x.startswith("E ")]
    erreurs = [x for x in lignes_e if re.match(r"^[A-Za-z_.]*(Error|Exception)\b", x)]
    if erreurs:  # « E   AttributeError: ... » : la ligne complète de la trace
        return erreurs[-1][:200]
    for ligne in sortie.splitlines():  # résumé -rA : « FAILED fichier::test - message »
        if ligne.startswith(("FAILED ", "ERROR ")) and " - " in ligne:
            resume = ligne.split(" - ", 1)[1].strip()
            if not resume.endswith("...") or not lignes_e:  # pytest tronque à la largeur
                return resume[:200]
    return lignes_e[0][:200] if lignes_e else None


def _nb_indices(candidat: dict[str, Any]) -> int:
    return sum(1 for s in (candidat.get("signals") or {}).values() if s.get("rank"))


# ---------------------------------------------------------------------------------------------
# Phrases : « Ce que fait l'agent »
# ---------------------------------------------------------------------------------------------


def _phrase_essai_rejete(ev: dict[str, Any]) -> str:
    rejet = ev.get("rejet")
    raison = str(ev.get("raison") or "").strip()
    if rejet == "llm":
        texte = "Ma réponse n'était pas un JSON valide"
    elif rejet == "api_privee":
        texte = f"Le test utilise du code privé ({raison})"
    elif rejet == "juge":
        texte = f"Le juge rejette le test : {raison}"
    else:  # echec_non_valide
        texte = f"Le test échoue pour une mauvaise raison ({raison})"
    return texte


def phrases(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Une phrase par action ou décision de l'agent, dans l'ordre du journal."""
    out: list[dict[str, Any]] = []
    numeros: dict[str, int] = {}  # nom de patch -> numéro d'affichage (1, 2, ...)
    serie = 0  # passages dans l'étape reproduce (le graphe en fait au plus MAX_REPRO_ATTEMPTS)

    def dire(ev: dict[str, Any], texte: str, etape: str | None = None) -> None:
        out.append(
            {
                "seq": ev.get("seq"),
                "ts": ev.get("ts"),
                "heure": _heure(ev.get("ts")),
                "texte": texte,
                "etape": etape,
            }
        )

    def essai(n: int) -> str:
        txt = f"essai {n}/{REPRO_TRIES}"
        return txt if serie <= 1 else f"{txt}, série {serie}/{MAX_REPRO_ATTEMPTS}"

    for ev in events:
        kind = ev.get("kind")
        if kind == "run_start":
            dire(ev, "Je lis la description du bug")
        elif kind == "step_start":
            step = ev.get("step")
            if step == "index":
                dire(ev, "Je lis le code du dépôt", "lire")
            elif step == "reproduce":
                serie += 1
                dire(ev, f"J'écris un test qui reproduit le bug ({essai(1)})", "reproduire")
            elif step == "localize":
                dire(ev, "Je cherche le code fautif", "trouver")
            elif step == "explain":
                dire(ev, "Je demande au modèle d'expliquer la cause", "expliquer")
            elif step == "generate_patches":
                dire(ev, "J'écris des correctifs", "corriger")
            elif step == "validate":
                dire(ev, "J'applique chaque correctif et je lance les tests", "corriger")
        elif kind == "log":
            m = _INDEX_RE.match(str(ev.get("text", "")))
            if m:
                dire(
                    ev, f"J'ai lu {m.group(1)} fichiers ({m.group(2)} fonctions et classes)", "lire"
                )
        elif kind == "repro_attempt":
            n = int(ev.get("attempt") or 0)
            if ev.get("ok"):
                dire(ev, f"Le test échoue comme prévu ({ev.get('raison')})", "reproduire")
                dire(ev, "Le juge confirme le test", "reproduire")
            else:
                texte = _phrase_essai_rejete(ev)
                if n < REPRO_TRIES:
                    dire(ev, f"{texte} : je réessaie", "reproduire")
                    dire(ev, f"J'écris un nouveau test ({essai(n + 1)})", "reproduire")
                else:
                    dire(ev, texte, "reproduire")
        elif kind == "repro_result" and not ev.get("ok"):
            dire(ev, f"Pas de test valide : {ev.get('detail')}", "reproduire")
        elif kind == "localize_result":
            cands = ev.get("candidates") or []
            if cands:
                c = cands[0]
                n = _nb_indices(c)
                indices = f"{n} indice{'s' if n > 1 else ''}"
                dire(ev, f"{c.get('symbol')} désignée par {indices} : classée n° 1", "trouver")
            else:
                dire(ev, "Aucune fonction suspecte trouvée", "trouver")
        elif kind == "explain_result":
            cause = ev.get("cause")
            if cause:
                lieu = f"{cause.get('file')}:{cause.get('line')}"
                dire(ev, f"Cause trouvée dans {cause.get('symbol')} ({lieu})", "expliquer")
            else:
                dire(ev, f"L'explication a échoué : {ev.get('erreur')}", "expliquer")
        elif kind == "patches":
            liste = ev.get("patches") or []
            for p in liste:
                numeros[p.get("name")] = len(numeros) + 1
            if liste:
                n = len(liste)
                dire(ev, f"J'ai écrit {n} correctif{'s' if n > 1 else ''}", "corriger")
            else:
                dire(
                    ev, f"Aucun correctif écrit : {ev.get('erreur') or 'réponse vide'}", "corriger"
                )
        elif kind == "validation":
            num = numeros.get(ev.get("name"), "?")
            if not ev.get("applied"):
                dire(ev, f"Correctif {num} rejeté : il ne s'applique pas au code", "corriger")
            elif not ev.get("passes_repro"):
                dire(ev, f"Correctif {num} rejeté : le bug est toujours là", "corriger")
            elif not ev.get("passes_regression"):
                dire(ev, f"Correctif {num} rejeté : des tests existants échouent", "corriger")
            else:
                dire(ev, f"Correctif {num} : tous les tests passent", "corriger")
        elif kind == "select":
            sel = ev.get("selected")
            if sel:
                dire(
                    ev,
                    f"Correctif {numeros.get(sel, '?')} retenu : tous les tests passent",
                    "corriger",
                )
            else:
                dire(ev, "Aucun correctif retenu", "corriger")
        elif kind == "stop_requested":
            dire(ev, "Arrêt demandé")
        elif kind == "error":
            dire(ev, f"Erreur : {ev.get('message')}")
        elif kind == "run_end":
            dire(ev, f"Analyse finie ({_STATUTS.get(ev.get('status'), ev.get('status'))})")
    return out


_STATUTS = {
    "termine": "terminée",
    "abandonne": "abandonnée",
    "arrete": "arrêtée",
    "erreur": "erreur",
}


# ---------------------------------------------------------------------------------------------
# Étapes
# ---------------------------------------------------------------------------------------------


def _etape_vide(cle: str, titre: str) -> dict[str, Any]:
    return {
        "cle": cle,
        "titre": titre,
        "etat": "attente",  # attente | en_cours | ok | echec | non_lancee
        "secondes": None,
        "en_cours_depuis": None,
        "resultat": None,
        "detail": None,
    }


def etapes(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Les 5 étapes, avec état, durée mesurée et résultat tirés du journal."""
    out = {cle: _etape_vide(cle, titre) for cle, titre, _ in ETAPES}
    ouvertes: dict[str, str] = {}  # étape du pipeline en cours -> ts de début
    secondes: dict[str, float] = {}
    vues: set[str] = set()
    fin: dict[str, Any] | None = None

    repro_essais: list[dict[str, Any]] = []
    repro_ok: bool | None = None
    index_log: tuple[int, int] | None = None
    issue_chars: int | None = None
    loc: dict[str, Any] | None = None
    cause_ev: dict[str, Any] | None = None
    tours: list[dict[str, Any]] = []
    validations: list[dict[str, Any]] = []
    select: dict[str, Any] | None = None

    for ev in events:
        kind = ev.get("kind")
        if kind == "step_start":
            ouvertes[ev["step"]] = ev.get("ts")
            if ev["step"] in PIPE_VERS_ETAPE:
                vues.add(PIPE_VERS_ETAPE[ev["step"]])
        elif kind == "step_end":
            ouvertes.pop(ev["step"], None)
            cle = PIPE_VERS_ETAPE.get(ev["step"])
            if cle:
                secondes[cle] = secondes.get(cle, 0.0) + float(ev.get("seconds") or 0.0)
            if ev["step"] == "ingest":
                issue_chars = ev.get("chars")
        elif kind == "log":
            m = _INDEX_RE.match(str(ev.get("text", "")))
            if m:
                index_log = (int(m.group(1)), int(m.group(2)))
        elif kind == "repro_attempt":
            repro_essais.append(ev)
        elif kind == "repro_result":
            repro_ok = bool(ev.get("ok")) or bool(repro_ok)
        elif kind == "localize_result":
            loc = ev
        elif kind == "explain_result":
            cause_ev = ev
        elif kind == "patches":
            tours.append(ev)
        elif kind == "validation":
            validations.append(ev)
        elif kind == "select":
            select = ev
        elif kind == "run_end":
            fin = ev

    # --- états et durées ---
    for cle, _, pipes in ETAPES:
        e = out[cle]
        if cle in secondes:
            e["secondes"] = round(secondes[cle], 1)
        en_cours = [ouvertes[p] for p in pipes if p in ouvertes]
        if en_cours and fin is None:
            e["etat"] = "en_cours"
            e["en_cours_depuis"] = en_cours[0]
        elif cle in vues:
            e["etat"] = "ok"
        elif fin is not None:
            e["etat"] = "non_lancee"

    # --- 1. Lire le code ---
    if index_log:
        out["lire"]["resultat"] = {
            "fichiers": index_log[0],
            "symboles": index_log[1],
            "caracteres_issue": issue_chars,
        }
    elif out["lire"]["etat"] == "ok" and fin is not None:
        out["lire"]["etat"] = "echec"

    # --- 2. Reproduire ---
    if repro_essais:
        dernier = repro_essais[-1]
        retenu = next((x for x in repro_essais if x.get("ok")), None)
        montre = retenu or dernier
        series = sum(1 for x in repro_essais if int(x.get("attempt") or 0) == 1)
        out["reproduire"]["resultat"] = {
            "ok": retenu is not None,
            "essai": int(montre.get("attempt") or 0),
            "essais_max": REPRO_TRIES,
            "serie": series,
            "series_max": MAX_REPRO_ATTEMPTS,
            "fichier": montre.get("file"),
            "code": montre.get("code"),
            "erreur": ligne_erreur(montre.get("output")),
            "raison": montre.get("raison"),
            "rejet": montre.get("rejet"),
            "juge_ok": retenu is not None,
            "juge": retenu.get("juge") if retenu else None,
            "essais_total": len(repro_essais),
        }
        out["reproduire"]["detail"] = {
            "essais": [
                {
                    k: x.get(k)
                    for k in ("attempt", "ok", "rejet", "raison", "juge", "file", "code", "output")
                }
                for x in repro_essais
            ]
        }
    if repro_ok is False and out["reproduire"]["etat"] == "ok":
        out["reproduire"]["etat"] = "echec"
    if repro_ok is None and out["reproduire"]["etat"] == "ok" and fin is not None:
        out["reproduire"]["etat"] = "echec"

    # --- 3. Trouver le code fautif ---
    if loc is not None:
        cands = loc.get("candidates") or []
        out["trouver"]["resultat"] = {
            "candidats": [
                {
                    "fichier": c.get("file"),
                    "fonction": c.get("symbol"),
                    "debut": c.get("line"),
                    "fin": c.get("end_line"),
                    "indices": _nb_indices(c),
                    "score": c.get("score"),
                    "largeur": largeur_score(c.get("score"), cands[:5]),
                }
                for c in cands[:5]
            ],
            "secours": bool(loc.get("fallback") or loc.get("ablation")),
        }
        out["trouver"]["detail"] = {
            "tests_en_echec": loc.get("failed"),
            "tests_reussis": loc.get("passed"),
            "couverture": loc.get("sbfl"),
            "candidats": cands,
        }
        if not cands and out["trouver"]["etat"] == "ok":
            out["trouver"]["etat"] = "echec"

    # --- 4. Expliquer la cause ---
    if cause_ev is not None:
        cause = cause_ev.get("cause")
        if cause:
            preuves = cause.get("evidence") or []
            out["expliquer"]["resultat"] = {
                "cause": cause.get("cause"),
                "fichier": cause.get("file"),
                "ligne": cause.get("line"),
                "fonction": cause.get("symbol"),
                "preuve": preuves[0] if preuves else None,
                "nb_preuves": len(preuves),
            }
            out["expliquer"]["detail"] = cause
        else:
            out["expliquer"]["resultat"] = {"erreur": cause_ev.get("erreur")}
            if out["expliquer"]["etat"] == "ok":
                out["expliquer"]["etat"] = "echec"

    # --- 5. Corriger et vérifier ---
    if tours or validations:
        numeros: dict[str, int] = {}
        patchs: dict[str, dict[str, Any]] = {}
        for t in tours:
            for p in t.get("patches") or []:
                numeros[p.get("name")] = len(numeros) + 1
                patchs[p.get("name")] = p
        par_nom = {v.get("name"): v for v in validations}
        choisi = select.get("selected") if select else None
        montre = choisi or (validations[-1].get("name") if validations else None)
        v = par_nom.get(montre)
        p = patchs.get(montre) or {}
        statut = select.get("statut_patch") if select else None
        out["corriger"]["resultat"] = {
            "retenu": choisi,
            "numero": numeros.get(montre) if montre else None,
            "nb_correctifs": len(numeros),
            "nb_tours": len(tours),
            "diff": [e.get("diff") or "" for e in p.get("edits") or []],
            "fichiers": [e.get("file") for e in p.get("edits") or []],
            "repro_passe": v.get("passes_repro") if v else None,
            "applique": v.get("applied") if v else None,
            "regression_passe": v.get("passes_regression") if v else None,
            "fichiers_tests": len(v.get("tests") or []) if v else None,
            "verifie": statut == VERIFIE,
            "statut": statut,
            "validations": [
                {
                    "numero": numeros.get(x.get("name")),
                    "nom": x.get("name"),
                    "applique": x.get("applied"),
                    "repro": x.get("passes_repro"),
                    "regression": x.get("passes_regression"),
                }
                for x in validations
            ],
            "erreur": next((t.get("erreur") for t in tours if t.get("erreur")), None),
        }
        out["corriger"]["detail"] = {
            "correctifs": [t.get("patches") for t in tours],
            "validations": validations,
            "choix": select,
        }
        if fin is not None and out["corriger"]["etat"] == "ok" and not choisi:
            out["corriger"]["etat"] = "echec"

    # Une analyse interrompue : l'étape en cours au moment de l'arrêt est en échec.
    if fin is not None and fin.get("status") in {"arrete", "erreur"}:
        for cle, _, pipes in ETAPES:
            if any(p in ouvertes for p in pipes):
                out[cle]["etat"] = "echec"
    return [out[cle] for cle, _, _ in ETAPES]


def synthese(events: list[dict[str, Any]], liste: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Ligne de fin : « Bug reproduit · cause trouvée dans X · correctif vérifié · 18 s »."""
    debut = next((e for e in events if e.get("kind") == "run_start"), None)
    fin = next((e for e in events if e.get("kind") == "run_end"), None)
    if fin is None:
        return None
    e = {x["cle"]: x for x in liste}
    morceaux = []
    statut = fin.get("status")
    if statut in {"arrete", "erreur"}:
        morceaux.append("Analyse arrêtée" if statut == "arrete" else "Analyse en erreur")
    rep = e["reproduire"]["resultat"]
    morceaux.append("Bug reproduit" if rep and rep.get("ok") else "Bug non reproduit")
    exp = e["expliquer"]["resultat"]
    if exp and exp.get("fonction"):
        morceaux.append(f"cause trouvée dans {exp['fonction']}")
    else:
        morceaux.append("cause non trouvée")
    cor = e["corriger"]["resultat"]
    if cor and cor.get("retenu"):
        morceaux.append("correctif vérifié" if cor.get("verifie") else "correctif NON vérifié")
    else:
        morceaux.append("aucun correctif retenu")
    duree = _secondes_entre((debut or {}).get("ts"), fin.get("ts"))
    if duree is not None:
        morceaux.append(f"{duree:.0f} s")
    ok = statut == "termine" and bool(cor and cor.get("retenu") and cor.get("verifie"))
    return {"texte": " · ".join(morceaux), "ok": ok, "statut": statut, "secondes": duree}


def largeur_score(score: Any, cands: list[dict[str, Any]]) -> int | None:
    """Largeur (en %) de la barre d'un suspect : son score RRF rapporté au meilleur score.

    None (pas de barre) si ce candidat ou l'un des candidats affichés n'a pas de score numérique.
    """
    scores = [c.get("score") for c in cands]
    if not isinstance(score, int | float) or not all(isinstance(x, int | float) for x in scores):
        return None
    haut = max(scores)
    return round(100 * score / haut) if haut > 0 else None


# ---------------------------------------------------------------------------------------------
# Modèle : bandeau et étiquettes « écrit par »
# ---------------------------------------------------------------------------------------------


def nom_modele(fichier: str | None) -> tuple[str | None, str | None]:
    """« Qwen3.5-9B-Q4_K_M.gguf » -> (« Qwen3.5-9B », « Q4_K_M ») : lu, jamais deviné."""
    if not fichier:
        return None, None
    stem = re.sub(r"\.gguf$", "", fichier.replace("\\", "/").rsplit("/", 1)[-1], flags=re.I)
    parts = stem.split("-")
    if len(parts) < 2:
        return stem, None
    return "-".join(parts[:2]), ("-".join(parts[2:]) or None)


def bandeau(meta: dict[str, Any] | None, en_ligne: bool, fichier_modele: str | None) -> dict:
    """Bandeau du modèle. Rejeu : gris ; injoignable : rouge ; sinon le nom lu sur /props."""
    if meta and meta.get("mode") == "rejeu":
        return {"etat": "rejeu", "texte": "Rejeu enregistré (sans LLM)"}
    if not en_ligne:
        return {"etat": "hors_ligne", "texte": "modèle hors ligne"}
    nom, quant = nom_modele(fichier_modele)
    return {
        "etat": "ok",
        "nom": nom or "inconnu",
        "quantification": quant,
        "texte": f"Modèle {nom or 'inconnu'}",
    }


def auteur(quoi: str, modele: str | None, rejeu: bool) -> str:
    """Étiquette « écrit par » : le modèle de l'analyse, ou la mention du rejeu."""
    qui = modele or "le modèle"
    if rejeu:
        return f"{quoi} par {qui} · réponse rejouée depuis l'enregistrement"
    return f"{quoi} par {qui}"


# ---------------------------------------------------------------------------------------------
# Résumé de chaque étape : phrase au passé, chiffres clés, auteur
# ---------------------------------------------------------------------------------------------


def _pl(n: int, mot: str, pluriel: str | None = None) -> str:
    return f"{n} {mot if n <= 1 else (pluriel or mot + 's')}"


def resume(etape: dict[str, Any], modele: str | None = None, rejeu: bool = False) -> dict | None:
    """Phrase au passé (segments ``[texte, en_valeur]``), chiffres clés ``[valeur, libellé]`` et
    auteur, construits uniquement depuis le résultat de l'étape. None tant qu'elle n'est pas finie.
    """
    r = etape.get("resultat")
    if etape.get("etat") not in {"ok", "echec"} or not r:
        return None
    cle = etape["cle"]
    if cle == "lire":
        return {
            "phrase": [
                [_pl(r["fichiers"], "fichier"), True],
                [f" et {r['symboles']} fonctions et classes lus.", False],
            ],
            "chiffres": [
                [str(r["fichiers"]), "fichiers"],
                [str(r["symboles"]), "fonctions et classes"],
            ],
            "auteur": None,
        }
    if cle == "reproduire":
        chiffres = [[f"{r['essai']}/{r['essais_max']}", "essai"]]
        if r.get("serie", 1) > 1:
            chiffres.append([f"{r['serie']}/{r['series_max']}", "série"])
        if r["ok"]:
            chiffres.append(["✓", "juge"])
            phrase = [
                ["Bug reproduit : le test ", False],
                ["échoue comme prévu", True],
                [".", False],
            ]
            qui = auteur("Test écrit", modele, rejeu) + " · validé par le juge"
        else:
            n = r.get("essais_total") or 0
            chiffres = [[str(n), "essais"]]
            phrase = [
                ["Bug non reproduit : ", False],
                ["aucun test valide", True],
                [f" après {_pl(n, 'essai')}.", False],
            ]
            qui = auteur("Tests écrits", modele, rejeu)
        return {"phrase": phrase, "chiffres": chiffres, "auteur": qui}
    if cle == "trouver":
        cands = r.get("candidats") or []
        if not cands:
            return {
                "phrase": [["Aucune fonction suspecte trouvée.", False]],
                "chiffres": [],
                "auteur": None,
            }
        c = cands[0]
        return {
            "phrase": [
                ["Code suspect n° 1 : ", False],
                [str(c["fonction"]), True],
                [f" ({c['fichier']}, lignes {c['debut']}\u2013{c['fin']}).", False],
            ],
            "chiffres": [["n° 1", f"sur {len(cands)}"], [f"{c['indices']}/3", "indices"]],
            "auteur": None,
        }
    if cle == "expliquer":
        if r.get("erreur"):
            return {
                "phrase": [["Explication ", False], ["impossible", True], [".", False]],
                "chiffres": [],
                "auteur": auteur("Demandée", modele, rejeu),
            }
        chiffres = [[f"ligne {r['ligne']}", "emplacement"]]
        if r.get("nb_preuves"):
            chiffres.append([str(r["nb_preuves"]), "preuve" + ("s" if r["nb_preuves"] > 1 else "")])
        return {
            "phrase": [
                ["Cause trouvée dans ", False],
                [str(r["fonction"]), True],
                [f" ({r['fichier']}, ligne {r['ligne']}).", False],
            ],
            "chiffres": chiffres,
            "auteur": auteur("Explication écrite", modele, rejeu),
        }
    # corriger
    n = r.get("nb_correctifs") or 0
    signe = {True: "✓", False: "✗", None: "—"}
    chiffres = []
    if r.get("retenu"):
        chiffres.append([str(r["numero"]), f"retenu sur {n}"])
    else:
        chiffres.append([str(n), "essayé" + ("s" if n > 1 else "")])
    if r.get("applique") is not False and r.get("repro_passe") is not None:
        chiffres.append([signe[r["repro_passe"]], "reproduction"])
        sans_tests = r.get("fichiers_tests") == 0
        chiffres.append(["—" if sans_tests else signe[r["regression_passe"]], "tests existants"])
    if r.get("retenu") and r.get("verifie"):
        fin_phrase = (
            " : le test de reproduction passe."
            if r.get("fichiers_tests") == 0
            else " : tous les tests passent."
        )
        phrase = [["Correctif ", False], ["vérifié", True], [fin_phrase, False]]
    elif r.get("retenu"):
        phrase = [
            ["Correctif retenu mais ", False],
            ["NON vérifié", True],
            [" : pas de test de reproduction valide.", False],
        ]
    else:
        phrase = [["Aucun correctif retenu", True], [f" sur {_pl(n, 'essayé', 'essayés')}.", False]]
    return {
        "phrase": phrase,
        "chiffres": chiffres,
        "auteur": auteur("Correctifs écrits", modele, rejeu) if n else None,
    }


def reflexions(events: list[dict[str, Any]], rejeu: bool = False) -> dict[int, float]:
    """Durée réelle des appels au modèle, mesurée entre deux événements : seq -> secondes.

    Seuls deux intervalles ne contiennent qu'un appel LLM : début de « explain » -> son résultat,
    début de « generate_patches » -> les correctifs. En rejeu, aucune (les réponses sont relues).
    """
    if rejeu:
        return {}
    out: dict[int, float] = {}
    debuts: dict[str, str] = {}
    fins = {"explain_result": "explain", "patches": "generate_patches"}
    for ev in events:
        if ev.get("kind") == "step_start" and ev.get("step") in fins.values():
            debuts[ev["step"]] = ev.get("ts")
        elif ev.get("kind") in fins:
            d = _secondes_entre(debuts.pop(fins[ev["kind"]], None), ev.get("ts"))
            if d is not None and d >= 0.1:
                out[ev["seq"]] = d
    return out


def titre_issue(texte: str | None) -> str | None:
    """Première ligne de l'issue soumise (« Titre : … » sans le préfixe)."""
    for ligne in (texte or "").splitlines():
        ligne = ligne.strip()
        if ligne:
            return re.sub(r"^titre\s*:\s*", "", ligne, flags=re.I)
    return None


def vue(
    events: list[dict[str, Any]], *, rejeu: bool = False, modele: str | None = None
) -> dict[str, Any]:
    """Tout ce que la page affiche, tiré du journal d'événements."""
    liste = etapes(events)
    for e in liste:
        e["resume"] = resume(e, modele, rejeu)
    debut = next((e for e in events if e.get("kind") == "run_start"), {})
    fin = next((e for e in events if e.get("kind") == "run_end"), None)
    ph = phrases(events)
    refl = reflexions(events, rejeu)
    for p in ph:
        if p["seq"] in refl:
            p["reflexion_s"] = refl[p["seq"]]
    finies = sum(1 for e in liste if e["etat"] in {"ok", "echec"})
    courante = next((i for i, e in enumerate(liste) if e["etat"] == "en_cours"), None)
    return {
        "etapes": liste,
        "phrases": ph,
        "synthese": synthese(events, liste),
        "fini": fin is not None,
        "statut": (fin or {}).get("status") or "en_cours",
        "debut": debut.get("ts"),
        "fin_ts": (fin or {}).get("ts"),
        "issue_titre": titre_issue(debut.get("issue")),
        "progression": 100 if fin is not None else round(100 * finies / len(liste)),
        "etape_courante": courante,
        "rejeu": rejeu,
        "modele": modele,
        "nb_evenements": len(events),
    }
