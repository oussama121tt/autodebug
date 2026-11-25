"""T3' — statistiques de l'évaluation reproduction seule.

Lit les JSONL produits par ``eval.t3_eval`` (un enregistrement par tâche), calcule le
taux de réussite avec un intervalle de confiance 95 % de Wilson pour chaque modèle,
puis le test de McNemar exact bilatéral 2B base contre 2B + LoRA sur les tâches
appariées. Le tableau Markdown est destiné au rapport ; aucune valeur n'est inventée :

    python -m eval.t3_stats
    python -m eval.t3_stats --out-dir data/t3_eval

Sorties locales (non versionnées) : ``data/t3_eval/t3_stats.json`` et
``data/t3_eval/t3_stats.md``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "t3_eval"
MODELES = ("2b", "2b-lora", "9b")
Z_95 = 1.959963984540054  # quantile 0,975 de la loi normale centrée réduite
SOURCE_EVAL = "swe_rebench/dev_easy"


def wilson(reussites: int, total: int, *, z: float = Z_95) -> tuple[float, float] | None:
    """Intervalle de confiance 95 % de Wilson pour une proportion binomiale."""
    if total <= 0:
        return None
    p = reussites / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    marge = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return round(max(0.0, centre - marge), 4), round(min(1.0, centre + marge), 4)


def charger(dossier: Path, modele: str) -> dict[str, dict[str, Any]]:
    """Dernier enregistrement par tâche (utile après ``--force``)."""
    chemin = dossier / modele / "resultats.jsonl"
    si_pas_la = "non mesuré"
    if not chemin.is_file():
        print(f"T3' stats : {chemin} ({si_pas_la})", file=sys.stderr)
        return {}
    enregs: dict[str, dict[str, Any]] = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if not ligne.strip():
            continue
        try:
            rec = json.loads(ligne)
        except ValueError:
            continue
        iid = rec.get("instance_id")
        if not isinstance(iid, str) or rec.get("source") != SOURCE_EVAL:
            continue
        enregs[iid] = rec
    return enregs


def apparier(
    donnees: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, dict[str, dict[str, Any]]]:
    """Mêmes tâches pour tous : retire, pour chaque modèle présent, toute tâche sans verdict
    (erreur d'infrastructure ou pas encore faite) chez l'un d'eux."""
    presents = [m for m, e in donnees.items() if e]
    communes: set[str] = set()
    if presents:
        communes = set.intersection(
            *({i for i, r in donnees[m].items() if "infra" not in r} for m in presents)
        )
    return {m: {i: r for i, r in e.items() if i in communes} for m, e in donnees.items()}


def resume_modeles(donnees: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    resultats: dict[str, Any] = {}
    for modele in MODELES:
        enregs = donnees.get(modele, {})
        total = len(enregs)
        reussites = sum(bool(r.get("ok")) for r in enregs.values())
        ic = wilson(reussites, total)
        resultats[modele] = {
            "n": total,
            "reussites": reussites,
            "taux": None if total == 0 else round(reussites / total, 4),
            "ic95_wilson": list(ic) if ic is not None else None,
            "passent_v2_avant_juge": sum(bool(r.get("v2_ok")) for r in enregs.values()),
        }
    return resultats


def mcnemar(base: dict[str, Any], lora: dict[str, Any]) -> dict[str, Any]:
    """McNemar exact bilatéral : b = base seul OK, c = LoRA seul OK."""
    communs = sorted(set(base) & set(lora))
    b = sum(bool(base[i].get("ok")) and not bool(lora[i].get("ok")) for i in communs)
    c = sum(not bool(base[i].get("ok")) and bool(lora[i].get("ok")) for i in communs)
    n = b + c
    if n == 0:
        p = 1.0
    else:
        m = min(b, c)
        p = min(1.0, 2 * sum(math.comb(n, i) for i in range(m + 1)) * 0.5**n)
    return {
        "paires_appariees": len(communs),
        "discordantes": n,
        "base_ok_lora_echec": b,
        "base_echec_lora_ok": c,
        "p_exact_bilateral": round(p, 6),
    }


def _cellule(valeur: Any) -> str:
    if valeur is None:
        return "non mesuré"
    if isinstance(valeur, float):
        return f"{valeur:.4f}".replace(".", ",")
    return str(valeur)


def markdown(resume: dict[str, Any], appareillage: dict[str, Any]) -> str:
    noms = {"2b": "2B base", "2b-lora": "2B + LoRA", "9b": "9B (référence)"}
    lignes = [
        "## T3' — reproduction seule sur dev_easy",
        "",
        "Critère v2 de l'agent gelé, 3 essais au plus, température 0, juge 9B pour les trois "
        "(en seconde passe). Taux = tests validés par v2 **et** le juge / tâches communes.",
        "",
        "| Modèle | Tâches | Passent v2 (avant juge) | Réussites | Taux | IC 95 % (Wilson) |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for modele in MODELES:
        r = resume[modele]
        ic = r["ic95_wilson"]
        ic_txt = f"[{_cellule(ic[0])} ; {_cellule(ic[1])}]" if ic is not None else "non mesuré"
        lignes.append(
            f"| {noms[modele]} | {_cellule(r['n'])} | {_cellule(r['passent_v2_avant_juge'])} "
            f"| {_cellule(r['reussites'])} | {_cellule(r['taux'])} | {ic_txt} |"
        )
    lignes += [
        "",
        "McNemar exact bilatéral, 2B base contre 2B + LoRA, sur les tâches appariées :",
        "",
        f"- paires appariées : **{appareillage['paires_appariees']}** ;",
        f"- base réussi / LoRA échoué : **{appareillage['base_ok_lora_echec']}** ;",
        f"- base échoué / LoRA réussi : **{appareillage['base_echec_lora_ok']}** ;",
        f"- p exact bilatéral : **{_cellule(appareillage['p_exact_bilateral'])}**.",
        "",
        "Règle écrite avant mesure : succès si 2B + LoRA > 2B de base (McNemar rapporté) ; "
        "la comparaison avec le 9B est descriptive.",
    ]
    return "\n".join(lignes) + "\n"


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("--out-dir", default=DATA, type=Path)
    args = parseur.parse_args(argv)
    donnees = apparier({m: charger(args.out_dir, m) for m in MODELES})
    resume = resume_modeles(donnees)
    appareillage = mcnemar(donnees["2b"], donnees["2b-lora"])
    rapport = {
        "source": "eval.t3_eval (dev_easy, 39 tâches valides au maximum)",
        "modeles": resume,
        "mcnemar_2b_vs_2b_lora": appareillage,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "t3_stats.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    texte = markdown(resume, appareillage)
    (args.out_dir / "t3_stats.md").write_text(texte, encoding="utf-8")
    print(texte, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
