"""Choix de la configuration F3 : applique la règle écrite dans docs/REPRISE.md (§ 0000000).

Règle (commitée le 25/11/2026, avant la fin des deux passes de dev_easy) :
- comparaison sur les tâches de dev_easy valides dans les DEUX passes ;
- critère 1 : nombre de tâches résolues (règle stricte) ; la plus grande valeur gagne ;
- à égalité, critère 2 : nombre de reproductions réussies ;
- toujours à égalité : ``secours,fenetres`` (la plus simple) ;
- McNemar (exact, par tâche) est rapporté mais ne décide pas.

Complément (25/11/2026, commité avant la fin de la passe 2, dont une partie a tourné en contexte
16k) : la règle est appliquée (1) à toutes les tâches valides communes, puis (2) en analyse de
sensibilité aux seules tâches dont les DEUX passes ont tourné en 32k. Même configuration : on la
prend. Divergence : ``secours,fenetres``. Les deux analyses sont rapportées.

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


CTX_PLEIN = 32768


def en_contexte_plein(a: dict, b: dict) -> tuple[dict, dict]:
    """Garde les tâches dont les DEUX passes ont lancé A1 avec un contexte de 32k."""

    def plein(rec: dict) -> bool:
        return (rec.get("llm_a1") or {}).get("contexte") == CTX_PLEIN

    ids = [i for i in a if i in b and plein(a[i]) and plein(b[i])]
    return {i: a[i] for i in ids}, {i: b[i] for i in ids}


def trancher(principale: dict, sensibilite: dict) -> dict:
    """Combine les deux décisions : accord -> cette configuration ; divergence -> la simple."""
    p, s = principale["configuration_choisie"], sensibilite["configuration_choisie"]
    if p == s:
        return {**principale, "accord": True}
    return {
        **principale,
        "configuration_choisie": CONFIG_A,
        "critere_decisif": "analyses divergentes (toutes tâches / 32k seul) : secours,fenetres",
        "accord": False,
    }


def lignes_analyse(titre: str, d: dict) -> list[str]:
    return [
        f"## {titre}",
        "",
        f"- Tâches valides dans les deux passes : **{d['paires']}**.",
        f"- Résolu strict : `{CONFIG_A}` = {d['resolu_strict'][CONFIG_A]} ; "
        f"`{CONFIG_B}` = {d['resolu_strict'][CONFIG_B]}.",
        f"- Reproductions : `{CONFIG_A}` = {d['reproductions'][CONFIG_A]} ; "
        f"`{CONFIG_B}` = {d['reproductions'][CONFIG_B]}.",
        f"- McNemar (rapporté, ne décide pas) : {d['mcnemar_resolu_strict']}.",
        f"- Désigne : `{d['configuration_choisie']}` ({d['critere_decisif']}).",
        "",
    ]


def main() -> int:
    a, b = load(CONFIG_A), load(CONFIG_B)
    res = compare(a, b)
    principale = decider(res)
    sensibilite = decider(compare(*en_contexte_plein(a, b)))
    out = {
        "A": CONFIG_A,
        "B": CONFIG_B,
        **trancher(principale, sensibilite),
        "analyse_principale": principale,
        "analyse_32k": sensibilite,
        "comparaison_complete": res["mesures"],
    }
    (RES / "choix_configuration.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    accord = "analyses concordantes" if out["accord"] else "analyses divergentes"
    md = [
        "# Choix de la configuration F3 (règle du 25/11/2026 et son complément 16k / 32k)",
        "",
        "> ENSEMBLE DE DÉVELOPPEMENT (dev_easy) : choix de réglage.",
        "",
        *lignes_analyse("Toutes les tâches valides communes", principale),
        *lignes_analyse("Sensibilité : tâches en 32k dans les deux passes", sensibilite),
        f"**Configuration choisie : `{out['configuration_choisie']}`** "
        f"({out['critere_decisif']} ; {accord}).",
    ]
    (RES / "choix_configuration.md").write_text(
        "\n".join(md) + "\n", encoding="utf-8", newline="\n"
    )
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
