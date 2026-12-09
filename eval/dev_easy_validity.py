"""Validité des environnements de dev_easy : taux d'invalides et appartenance au split ``filtered``.

Hypothèse à tester (chef de projet, 24/11/2026) : dev_easy a été tiré du split ``test`` complet de
SWE-rebench, alors que ``eval/inventory.py`` lisait le split ``filtered`` (sous-ensemble trié par
Nebius) ; les environnements invalides viendraient de tâches absentes de ``filtered``.

Pour chaque tâche de dev_easy : checkpoint (valide / invalide / pas encore traitée), cause de
l'invalidité (installation échouée, référence qui ne passe pas, patch vide qui résout, erreur
d'infrastructure), et présence dans ``filtered`` par ``instance_id`` (parquet de data/raw lu par le
harnais). L'environnement est le même pour toutes les configurations F3 : on fusionne les dossiers
``eval/results/dev_easy_f3_*/``.

Le split ``test`` n'est pas dans data/raw de cette copie : l'appartenance à ``test`` n'est pas
re-vérifiée (dev_easy en est tiré par construction, voir docs/F2_notes.md).

Seuil : plus de 25 % d'invalides parmi les tâches traitées => dev_easy_v2 à construire
(``python -m eval.build_dev_easy_v2``).

Usage : python -m eval.dev_easy_validity
Sortie : eval/results/dev_easy_validity.json et .md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
SET_FILE = ROOT / "eval" / "sets" / "dev_easy.txt"
SEUIL = 0.25


def filtered_ids() -> set[str]:
    import pyarrow.parquet as pq
    from eval.swe_harness import PARQUET

    return {r["instance_id"] for r in pq.read_table(PARQUET, columns=["instance_id"]).to_pylist()}


def load_all() -> dict[str, dict]:
    """Checkpoints de toutes les configurations (le premier trouvé par tâche)."""
    recs: dict[str, dict] = {}
    for d in sorted(RES.glob("dev_easy_f3_*")):
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.json")):
            recs.setdefault(p.stem, json.loads(p.read_text(encoding="utf-8")))
    return recs


def cause_invalidite(rec: dict) -> str:
    """Catégorie lisible de l'invalidité d'un checkpoint (« non mesuré » sinon)."""
    if rec.get("erreur_infra"):
        return "erreur d'infrastructure"
    ctl = rec.get("controle") or {}
    raison = ((ctl.get("reference_detail") or {}).get("raison")) or ""
    if rec.get("harnais_install_rc") not in (None, 0) or "installation" in raison:
        return "installation échouée"
    if ctl.get("vide_resolu") or ctl.get("vide_resolu_ajuste"):
        return "le patch vide résout la tâche"
    if ctl and not ctl.get("reference_resolu"):
        return "la référence ne passe pas les tests"
    return "non mesuré"


def analyse(ids: list[str], recs: dict[str, dict], filtered: set[str]) -> dict:
    taches = []
    for i in ids:
        r = recs.get(i)
        etat = "non traitée" if r is None else ("invalide" if r.get("env_invalide") else "valide")
        row = {"instance_id": i, "etat": etat, "dans_filtered": i in filtered}
        if etat == "invalide":
            row["cause"] = cause_invalidite(r)
            row["install_rc"] = r.get("harnais_install_rc")
            tail = r.get("harnais_install_tail")
            row["install_tail"] = tail[-600:] if tail else "non conservé (nuit 1 sans diagnostic)"
        taches.append(row)
    traitees = [t for t in taches if t["etat"] != "non traitée"]
    invalides = [t for t in taches if t["etat"] == "invalide"]
    taux = len(invalides) / len(traitees) if traitees else None
    return {
        "taches": len(ids),
        "traitees": len(traitees),
        "invalides": len(invalides),
        "taux_invalides_parmi_traitees": None if taux is None else round(taux, 3),
        "invalides_sur_40_si_taux_constant": None if taux is None else round(taux * len(ids), 1),
        "dans_filtered_total": sum(t["dans_filtered"] for t in taches),
        "invalides_dans_filtered": sum(t["dans_filtered"] for t in invalides),
        "invalides_hors_filtered": [t["instance_id"] for t in invalides if not t["dans_filtered"]],
        "dev_easy_v2_requis": bool(taux is not None and taux > SEUIL),
        "seuil": SEUIL,
        "detail": taches,
    }


def main() -> int:
    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    out = analyse(ids, load_all(), filtered_ids())
    (RES / "dev_easy_validity.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    taux = out["taux_invalides_parmi_traitees"]
    md = [
        "# Validité des environnements de dev_easy",
        "",
        "> ENSEMBLE DE DÉVELOPPEMENT : chiffres de réglage.",
        "",
        f"- Tâches traitées : **{out['traitees']}/{out['taches']}** ; "
        f"invalides : **{out['invalides']}**"
        + ("" if taux is None else f" (**{100 * taux:.0f} %** des traitées)."),
        f"- Présentes dans le split `filtered` : **{out['dans_filtered_total']}/{out['taches']}** ;"
        f" invalides présentes dans `filtered` : "
        f"{out['invalides_dans_filtered']}/{out['invalides']}.",
        f"- Seuil {int(SEUIL * 100)} % dépassé (dev_easy_v2 requis) : "
        f"**{'oui' if out['dev_easy_v2_requis'] else 'non'}**.",
        "",
        "| Tâche invalide | dans `filtered` | cause | rc install |",
        "|---|---|---|---|",
    ]
    for t in out["detail"]:
        if t["etat"] == "invalide":
            md.append(
                f"| {t['instance_id']} | {'oui' if t['dans_filtered'] else 'NON'} | {t['cause']} | "
                f"{t['install_rc']} |"
            )
    (RES / "dev_easy_validity.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
