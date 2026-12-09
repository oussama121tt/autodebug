"""Décision F3 : applique la règle écrite dans docs/REPRISE.md (§ 000) aux passes de mesure.

Passes (eval/results/toybugs_eval_<tag>.json), 27 jouets, 9B :
  aucune, aucune_bis (bruit), secours, fenetres, repro (une correction seule), toutes (= « apres »).

Règle (fixée avant lecture des résultats) :
- bruit B = jouets (parmi les 24 nouveaux) dont « corrige vraiment » change entre aucune
  et aucune_bis ;
- effet net d'une correction = (faux -> vrai) - (vrai -> faux) par rapport à aucune ;
- GARDÉE si effet net >= 0 ou perte nette <= B ; DÉSACTIVÉE sinon ;
- historiques : la configuration retenue ne perd ni « corrige vraiment » ni « patch vérifié » sur
  les 3 jouets historiques, sauf un jouet qui bascule déjà entre aucune et aucune_bis.

Usage : python -m eval.f3_decision
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
TAGS = {
    "aucune": "9b_27_f3_aucune",
    "aucune_bis": "9b_27_f3_aucune_bis",
    "secours": "9b_27_f3_secours",
    "fenetres": "9b_27_f3_fenetres",
    "repro": "9b_27_f3_repro",
    "toutes": "9b_27_apres",
}
CORRECTIONS = ("secours", "fenetres", "repro")
MESURES = {
    "corrige_vraiment": lambda r: r["corrige_vraiment"].get("corrige_vraiment") is True,
    "reproduction": lambda r: bool(r["reproduction"].get("reproduction_ok")),
    "explication": lambda r: bool(r["explication"]["explication_correcte"]),
    "patch_verifie": lambda r: r["statut_patch"] == "vérifié par reproduction",
    "rang_1": lambda r: r["rang_bonne_fonction"] == 1,
    "rang_top5": lambda r: r["rang_bonne_fonction"] is not None,
}


POST_HOC = {
    "statut": (
        "DÉCISION POST HOC du chef de projet (23/11/2026, soir), prise après lecture des "
        "passes ; elle ne fait pas partie de la règle fixée avant les mesures."
    ),
    "motifs": [
        (
            "Les jouets ne peuvent pas tester `secours` (la reproduction y réussit presque "
            "toujours) ni `fenetres` (aucun fichier de plus de 400 lignes) : leur « perte » est "
            "le jouet instable `bug_mutable_notes`. Ces deux corrections répondent à des "
            "défauts avérés sur de vrais bugs."
        ),
        (
            "`repro` a un signal négatif sur les jouets, où les imports sont triviaux ; elle "
            "visait les imports faux des vrais projets (6 échecs sur 11 en E4)."
        ),
    ],
    "decision": (
        "Les trois corrections sont jugées sur dev_easy (40 vrais bugs), pas sur les jouets : "
        "nuit 1 = secours,fenetres ; nuit 2 = secours,fenetres,repro ; nuit 3 = aucune."
    ),
    "limite": (
        "Le bruit B = 1 vient d'une seule paire de passes (aucune / aucune-bis) : il est "
        "probablement sous-estimé."
    ),
}


def load(tag: str) -> dict[str, dict]:
    path = RES / f"toybugs_eval_{tag}.json"
    return {r["cas"]: r for r in json.loads(path.read_text(encoding="utf-8"))["cas"]}


def compare(base: dict, other: dict, measure: str, cases: list[str]) -> dict:
    f = MESURES[measure]
    gains = [c for c in cases if not f(base[c]) and f(other[c])]
    pertes = [c for c in cases if f(base[c]) and not f(other[c])]
    return {"gains": gains, "pertes": pertes, "net": len(gains) - len(pertes)}


def decide(net: int, noise: int) -> str:
    """GARDÉE si effet net >= 0 ou perte nette <= bruit ; DÉSACTIVÉE sinon."""
    if net >= 0:
        return "gardée"
    return "gardée (perte dans le bruit)" if -net <= noise else "désactivée"


def main() -> int:
    runs = {name: load(tag) for name, tag in TAGS.items()}
    nouveaux = sorted(c for c, r in runs["aucune"].items() if not r["historique"])
    historiques = sorted(c for c, r in runs["aucune"].items() if r["historique"])
    noise_cmp = {m: compare(runs["aucune"], runs["aucune_bis"], m, nouveaux) for m in MESURES}
    flips = {m: len(v["gains"]) + len(v["pertes"]) for m, v in noise_cmp.items()}
    noise = flips["corrige_vraiment"]
    out: dict = {
        "bruit_B": noise,
        "bruit_par_mesure_basculements": flips,
        "bruit_jouets_corrige_vraiment": noise_cmp["corrige_vraiment"],
        "corrections": {},
    }
    for name in (*CORRECTIONS, "toutes"):
        per = {m: compare(runs["aucune"], runs[name], m, nouveaux) for m in MESURES}
        main_m = per["corrige_vraiment"]
        out["corrections"][name] = {
            "corrige_vraiment": main_m,
            "decision": decide(main_m["net"], noise),
            "autres_mesures_net": {m: v["net"] for m, v in per.items()},
            "autres_mesures_detail": {
                m: {"gains": len(v["gains"]), "pertes": len(v["pertes"])} for m, v in per.items()
            },
        }
    kept = [
        c for c in CORRECTIONS if not out["corrections"][c]["decision"].startswith("désactivée")
    ]
    out["retenues"] = kept
    out["configuration_retenue"] = ",".join(kept) if kept else "aucune"
    measured = {"aucune": set(), "toutes": set(CORRECTIONS), **{c: {c} for c in CORRECTIONS}}
    match = next((n for n, s in measured.items() if s == set(kept)), None)
    out["configuration_deja_mesuree"] = match
    # jouets historiques : comparés pour la configuration retenue si elle a été mesurée
    if match:
        bruit_hist = {
            m: compare(runs["aucune"], runs["aucune_bis"], m, historiques)
            for m in ("corrige_vraiment", "patch_verifie")
        }
        bascule = {c for v in bruit_hist.values() for c in v["gains"] + v["pertes"]}
        hist = {
            m: compare(runs["aucune"], runs[match], m, historiques)
            for m in ("corrige_vraiment", "patch_verifie")
        }
        pertes = {m: [c for c in v["pertes"] if c not in bascule] for m, v in hist.items()}
        out["historiques"] = {"pertes_hors_bruit": pertes, "ok": not any(pertes.values())}
    else:
        out["historiques"] = {"ok": None, "note": "configuration non mesurée : passe à lancer"}
    out["decision_post_hoc"] = POST_HOC
    (RES / "f3_decision.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
