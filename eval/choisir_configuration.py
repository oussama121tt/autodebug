"""Choix de la configuration F3 : applique la règle écrite dans docs/REPRISE.md (§ 0000000).

Règle (commitée le 25/11/2026, avant la fin des deux passes de dev_easy) :
- comparaison sur les tâches de dev_easy valides dans les DEUX passes ;
- critère 1 : nombre de tâches résolues (règle stricte) ; la plus grande valeur gagne ;
- à égalité, critère 2 : nombre de reproductions réussies ;
- toujours à égalité : ``secours,fenetres`` (la plus simple) ;
- McNemar (exact, par tâche) est rapporté mais ne décide pas.

Passe A = ``secours,fenetres`` ; passe B = ``secours,fenetres,repro``.

Usage : python -m eval.choisir_configuration
Sortie : eval/results/choix_configuration.json et .md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from eval.compare_nuits import compare, load

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
CONFIG_A = "secours,fenetres"
CONFIG_B = "secours,fenetres,repro"


def decider(res: dict) -> dict:
    """Applique la règle à une comparaison (``compare_nuits.compare``) ; fonction pure."""
    m = res["mesures"]
    resolu_a, resolu_b = m["resolu_strict"]["A"]["k"], m["resolu_strict"]["B"]["k"]
    repro_a, repro_b = m["reproduction"]["A"]["k"], m["reproduction"]["B"]["k"]
    if resolu_a != resolu_b:
        gagnante = CONFIG_A if resolu_a > resolu_b else CONFIG_B
        critere = "critère 1 : tâches résolues (strict)"
    elif repro_a != repro_b:
        gagnante = CONFIG_A if repro_a > repro_b else CONFIG_B
        critere = "critère 2 : reproductions réussies (égalité sur les tâches résolues)"
    else:
        gagnante = CONFIG_A
        critere = "égalité complète : la configuration la plus simple (secours,fenetres)"
    return {
        "configuration_choisie": gagnante,
        "critere_decisif": critere,
        "resolu_strict": {CONFIG_A: resolu_a, CONFIG_B: resolu_b},
        "reproductions": {CONFIG_A: repro_a, CONFIG_B: repro_b},
        "paires": res["paires"],
        "mcnemar_resolu_strict": {
            "A_seul": m["resolu_strict"]["A_seul"],
            "B_seul": m["resolu_strict"]["B_seul"],
            "p_exact": m["resolu_strict"]["mcnemar_p_exact"],
            "decide": False,  # rapporté, ne décide pas
        },
    }


def main() -> int:
    res = compare(load(CONFIG_A), load(CONFIG_B))
    out = {"A": CONFIG_A, "B": CONFIG_B, **decider(res), "comparaison_complete": res["mesures"]}
    (RES / "choix_configuration.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    md = [
        "# Choix de la configuration F3 (règle du 25/11/2026)",
        "",
        "> ENSEMBLE DE DÉVELOPPEMENT (dev_easy) : choix de réglage.",
        "",
        f"- Tâches valides dans les deux passes : **{out['paires']}**.",
        f"- Résolu strict : `{CONFIG_A}` = {out['resolu_strict'][CONFIG_A]} ; "
        f"`{CONFIG_B}` = {out['resolu_strict'][CONFIG_B]}.",
        f"- Reproductions : `{CONFIG_A}` = {out['reproductions'][CONFIG_A]} ; "
        f"`{CONFIG_B}` = {out['reproductions'][CONFIG_B]}.",
        f"- McNemar (rapporté, ne décide pas) : {out['mcnemar_resolu_strict']}.",
        "",
        f"**Configuration choisie : `{out['configuration_choisie']}`** ({out['critere_decisif']}).",
    ]
    (RES / "choix_configuration.md").write_text(
        "\n".join(md) + "\n", encoding="utf-8", newline="\n"
    )
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
