"""Toybugs, agent gelé (EXPLORATOIRE, ajouté après le final) : tableaux et IC de Wilson.

Lit ``eval/results/toybugs_final/toybugs_eval_final_gel.json`` (produit par
``python -m eval.toybugs_eval --model qwen3.5-9b --f3 secours,fenetres --tag final_gel``, puis
déplacé) et les résultats antérieurs ``eval/results/toybugs_eval_9b_27_*.json`` (versions d'avant
le gel, pour comparaison seulement). Écrit ``eval/results/toybugs_final/toybugs_final.md`` et
``toybugs_final.json`` :

    python -m eval.toybugs_final
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DOSSIER = ROOT / "eval" / "results" / "toybugs_final"
SOURCE = DOSSIER / "toybugs_eval_final_gel.json"
ANTERIEURS = sorted((ROOT / "eval" / "results").glob("toybugs_eval_9b_27_*.json"))
Z = 1.959963984540054
CRITERES = (
    ("reproduit", "Reproduit (oracle)"),
    ("top5", "Bonne fonction dans le top 5"),
    ("verifie", "Correctif vérifié par reproduction"),
    ("oracle", "Correct selon l'oracle (test caché)"),
)


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    m = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (max(0.0, c - m), min(1.0, c + m))


def indicateurs(cas: dict[str, Any]) -> dict[str, bool]:
    return {
        "reproduit": bool(cas["reproduction"].get("reproduction_ok")),
        "top5": cas["rang_bonne_fonction"] is not None,
        "verifie": cas["statut_patch"] == "vérifié par reproduction",
        "oracle": cas["corrige_vraiment"].get("corrige_vraiment") is True,
    }


def cellule(k: int, n: int) -> str:
    a, b = wilson(k, n)
    return f"{k}/{n} [{100 * a:.0f} ; {100 * b:.0f} %]"


def tableau(groupes: dict[str, list[dict[str, bool]]], titre: str) -> list[str]:
    lignes = [
        f"| {titre} | n | " + " | ".join(lib for _, lib in CRITERES) + " |",
        "|---|---:|" + "---|" * len(CRITERES),
    ]
    for nom, rows in groupes.items():
        n = len(rows)
        cel = [cellule(sum(r[c] for r in rows), n) for c, _ in CRITERES]
        lignes.append(f"| {nom} | {n} | " + " | ".join(cel) + " |")
    return lignes


def main() -> int:
    d = json.loads(SOURCE.read_text(encoding="utf-8"))
    cas = d["cas"]
    rows = [(c, indicateurs(c)) for c in cas]
    tous = {"Tous (27)": [r for _, r in rows]}
    par_diff: dict[str, list[dict[str, bool]]] = {}
    par_fam: dict[str, list[dict[str, bool]]] = {}
    for c, r in rows:
        par_diff.setdefault(c.get("difficulte") or "historique (sans méta)", []).append(r)
        par_fam.setdefault(c.get("famille") or "historique (sans méta)", []).append(r)
    comparaison = []
    for f in ANTERIEURS:
        a = json.loads(f.read_text(encoding="utf-8"))["resume"]
        comparaison.append(
            {
                "fichier": f.name,
                "f3": a.get("f3"),
                "reproduit": a["reproduction_ok"],
                "top5": a["rang_top5"],
                "verifie": a["patch_verifie_par_reproduction"],
                "oracle": a["corrige_vraiment"],
                "n": a["cas"],
            }
        )
    gel = {k: sum(r[k] for _, r in rows) for k, _ in CRITERES}
    lignes = [
        "# Toybugs : agent gelé (EXPLORATOIRE)",
        "",
        "> Analyse **exploratoire ajoutée après le final** (09/12/2026), sans aucune"
        " modification de",
        "> l'agent (tag `gel-agent`, F3 = `secours,fenetres`, Qwen3.5-9B Q4_K_M local)."
        " Bugs contrôlés",
        "> et synthétiques : ces chiffres ne valent pas pour de vrais bugs. Source :",
        "> `toybugs_eval_final_gel.json` (même dossier) ; script `eval/toybugs_final.py`.",
        "",
        f"Durée totale : {d['resume']['duree_totale_s']} s pour {len(cas)} cas. IC 95 % de Wilson.",
        "",
        *tableau(tous, "Ensemble"),
        "",
        "**Par difficulté**",
        "",
        *tableau(dict(sorted(par_diff.items())), "Difficulté"),
        "",
        "**Par famille** (effectifs de 1 à 3 : purement descriptif)",
        "",
        *tableau(dict(sorted(par_fam.items())), "Famille"),
        "",
        "**Comparaison avec les versions antérieures (avant le gel, 23/11/2026)** : comptes seuls,",
        "pour situer ; seuls les chiffres ci-dessus sont ceux de l'agent gelé.",
        "",
        "| Version | F3 | Reproduit | Top 5 | Vérifié | Oracle |",
        "|---|---|---:|---:|---:|---:|",
        f"| **agent gelé (09/12)** | secours,fenetres | {gel['reproduit']} | {gel['top5']} | "
        f"{gel['verifie']} | {gel['oracle']} |",
    ]
    for a in comparaison:
        lignes.append(
            f"| `{a['fichier']}` | {a['f3']} | {a['reproduit']} | {a['top5']} | {a['verifie']} | "
            f"{a['oracle']} |"
        )
    lignes += [
        "",
        "**Détail par cas**",
        "",
        "| Cas | Famille | Difficulté | Reproduit | Rang | Vérifié | Oracle |",
        "|---|---|---|---|---:|---|---|",
    ]
    for c, r in rows:
        lignes.append(
            f"| {c['cas']} | {c.get('famille') or '—'} | {c.get('difficulte') or '—'} | "
            f"{'oui' if r['reproduit'] else 'non'} | {c['rang_bonne_fonction'] or '—'} | "
            f"{'oui' if r['verifie'] else 'non'} | {'oui' if r['oracle'] else 'non'} |"
        )
    (DOSSIER / "toybugs_final.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    sortie = {
        "etiquette": "exploratoire, ajoutée après le final",
        "agent": "gel-agent, F3 secours,fenetres, qwen3.5-9b",
        "n": len(cas),
        "totaux": {k: {"k": v, "ic95_wilson": list(wilson(v, len(cas)))} for k, v in gel.items()},
        "anterieurs": comparaison,
    }
    (DOSSIER / "toybugs_final.json").write_text(
        json.dumps(sortie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("\n".join(lignes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
