"""T3' — analyse EXPLORATOIRE de l'échec (lecture de fichiers seulement, CPU, aucune génération).

Lit ``data/t3_eval/<modele>/{generations,resultats,llm}.jsonl`` et ``data/ft/t3_{train,val}.jsonl``,
imprime des tableaux Markdown et écrit ``data/t3_eval/analyse_echec.json`` :

    python -m eval.t3_analyse_echec

Classement d'un essai (une proposition de test du modèle) :
- ``mal_formee`` : sortie invalide pour le nœud (JSON coupé à 1 500 tokens) ou aucun test collecté ;
- ``import_syntaxe`` : syntaxe invalide, ImportError / ModuleNotFoundError / SyntaxError ;
- ``api_privee`` : import ou attribut privé, refusé par la règle de l'agent gelé ;
- ``passe_sur_bogue`` : le test passe sur le code bogué ;
- ``autre_echec`` : le test échoue pour une autre raison (NameError, fixture absente, erreur levée
  par le test lui-même) ;
- ``passe_v2`` : test retenu par le critère v2 (puis soumis au juge 9B).
Une tâche est classée par son issue finale : réussite, rejet du juge 9B, sinon la catégorie du
dernier essai.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "t3_eval"
FT = ROOT / "data" / "ft"
MODELES = ("2b", "2b-lora", "9b")
MAX_LONGUEUR = 4096  # max_length de l'entraînement (train_report.json)
MAX_TOKENS = 1500  # sortie de l'évaluation T3'
CATEGORIES = (
    "mal_formee",
    "import_syntaxe",
    "api_privee",
    "passe_sur_bogue",
    "autre_echec",
)


def lire(chemin: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in chemin.read_text(encoding="utf-8").splitlines() if x.strip()]


def categorie(t: dict[str, Any]) -> str:
    rejet, raison = t.get("rejet"), str(t.get("raison") or "")
    if rejet is None:
        return "passe_v2"
    if rejet == "llm" or "no tests ran" in raison:
        return "mal_formee"
    if "syntaxe invalide" in raison or any(
        e in raison for e in ("ImportError", "ModuleNotFoundError", "SyntaxError")
    ):
        return "import_syntaxe"
    if rejet == "api_privee":
        return "api_privee"
    if "passe sur le code bogué" in raison:
        return "passe_sur_bogue"
    return "autre_echec"


def boucle(texte: str) -> bool:
    """La fin de la sortie répète un même segment au moins trois fois."""
    fin = texte[-3000:]
    return any(fin.count(fin[-n:]) >= 3 for n in (30, 60, 120, 240))


def quantiles(v: list[int]) -> dict[str, Any]:
    if not v:
        return {"n": 0}
    s = sorted(v)
    return {
        "n": len(s),
        "mediane": statistics.median(s),
        "p90": s[int(0.9 * (len(s) - 1))],
        "max": s[-1],
    }


def main() -> int:
    sortie: dict[str, Any] = {"etiquette": "exploratoire", "modeles": {}}
    for m in MODELES:
        gens = {g["instance_id"]: g for g in lire(DATA / m / "generations.jsonl")}
        res = {r["instance_id"]: r for r in lire(DATA / m / "resultats.jsonl")}
        essais: Counter[str] = Counter()
        taches: Counter[str] = Counter()
        for iid, g in gens.items():
            tent = g.get("tentatives") or []
            for t in tent:
                essais[categorie(t)] += 1
            r = res[iid]
            if r.get("ok"):
                taches["reussite"] += 1
            elif g.get("v2_ok"):
                taches["rejet_juge_9b"] += 1
            else:
                taches[categorie(tent[-1]) if tent else "mal_formee"] += 1
        appels = [x for x in lire(DATA / m / "llm.jsonl") if x.get("node") == "reproduce"]
        ko = [x for x in appels if not x.get("ok")]
        sortie["modeles"][m] = {
            "essais": dict(essais),
            "taches": dict(taches),
            "appels_reproduce": len(appels),
            "appels_invalides": len(ko),
            "invalides_a_1500_tokens": sum(
                (x.get("completion_tokens") or 0) >= MAX_TOKENS for x in ko
            ),
            "invalides_en_boucle": sum(boucle(str(x.get("response") or "")) for x in ko),
            "tokens_sortie_valides": quantiles(
                [
                    x["completion_tokens"]
                    for x in appels
                    if x.get("ok") and x.get("completion_tokens")
                ]
            ),
            "tokens_prompt": quantiles(
                [x["prompt_tokens"] for x in appels if x.get("prompt_tokens")]
            ),
            "prompts_sup_4096": sum((x.get("prompt_tokens") or 0) > MAX_LONGUEUR for x in appels),
            "prompt_plus_1500_sup_4096": sum(
                (x.get("prompt_tokens") or 0) + MAX_TOKENS > MAX_LONGUEUR for x in appels
            ),
        }
    ft: dict[str, Any] = {}
    for nom in ("t3_train", "t3_val"):
        ex = lire(FT / f"{nom}.jsonl")
        p = [int(e["n_prompt_tokens"]) for e in ex]
        c = [int(e["n_completion_tokens"]) for e in ex]
        ft[nom] = {
            "sources": dict(Counter(e["source"] for e in ex)),
            "tokens_prompt": quantiles(p),
            "tokens_completion": quantiles(c),
            "prompt_plus_completion_sup_4096": sum(
                a + b > MAX_LONGUEUR for a, b in zip(p, c, strict=True)
            ),
            "completion_sup_1500": sum(b > MAX_TOKENS for b in c),
        }
    sortie["entrainement"] = ft
    sortie["perte_validation_par_source"] = "non mesuré (pertes.jsonl : perte globale seulement)"
    (DATA / "analyse_echec.json").write_text(
        json.dumps(sortie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(sortie, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
