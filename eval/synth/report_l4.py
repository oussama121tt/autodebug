"""L4 : résultats du pilote synthétique (eval/sets/synth60.txt) avec intervalles bootstrap à 95 %.

- Lit eval/results/l3/<cas>.json (une ligne par cas).
- Métriques : reproduction, Acc@1 et Acc@5 du pipeline et du BM25 seul (mêmes cas), sélection de
  patch, taux de correction, statuts (erreur, timeout, non lancé), durée médiane, ventilation.
- Intervalles : bootstrap 95 % (10 000 rééchantillonnages, graine 42) ; test de McNemar exact sur
  Acc@5 apparié (pipeline contre BM25).
- Sortie : eval/results/synth60.json et eval/results/synth60.md.

Usage : uv run python -m eval.synth.report_l4
"""

from __future__ import annotations

import json
import os
import statistics
from pathlib import Path

from eval.localize_loc200 import bootstrap_ci, mcnemar_exact

from autodebug.pipeline import STATUT_NON_VERIFIE

ROOT = Path(__file__).resolve().parents[2]
SET_FILE = ROOT / "eval" / "sets" / "synth60.txt"
RESULTS = ROOT / "eval" / "results"
L3_DIR = os.environ.get("AUTODEBUG_L3_DIR", "l3")
L3 = RESULTS / L3_DIR
# Passe 2B (« l3 ») : noms historiques synth60.json/.md ; autre passe : suffixe du dossier.
_SUFFIX = "" if L3_DIR == "l3" else "_" + L3_DIR
OUT_JSON = RESULTS / f"synth60{_SUFFIX}.json"
OUT_MD = RESULTS / f"synth60{_SUFFIX}.md"


def _statut(r: dict) -> str:
    """Statut du patch. Sans champ (anciens résultats) : vérifié si la reproduction est valide."""
    if not r.get("patch_selectionne"):
        return "aucun patch"
    if r.get("statut_patch"):
        return r["statut_patch"]
    return "vérifié par reproduction" if r.get("reproduit") else STATUT_NON_VERIFIE


def _load() -> list[dict]:
    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    rows = []
    for case in ids:
        f = L3 / f"{case}.json"
        rows.append(
            json.loads(f.read_text(encoding="utf-8"))
            if f.exists()
            else {"case": case, "status": "non_lance"}
        )
    return rows


def _ci(flags: list[bool]) -> dict:
    if not flags:
        return {"n": 0}
    mean, lo, hi = bootstrap_ci([1.0 if f else 0.0 for f in flags])
    k = sum(flags)
    return {"n": len(flags), "k": k, "taux": round(mean, 3), "ic95": [round(lo, 3), round(hi, 3)]}


def _acc(ranks: list[int | None], k: int) -> list[bool]:
    return [r is not None and r <= k for r in ranks]


def main() -> int:
    rows = _load()
    n = len(rows)
    ran = [r for r in rows if r.get("status") == "ok"]
    loc = [
        r for r in ran if r.get("reproduit")
    ]  # localisation exécutée seulement après reproduction
    timeouts = sum(r.get("status") == "timeout" for r in rows)
    errors = sum(r.get("status") == "erreur" for r in rows)
    not_run = sum(r.get("status") == "non_lance" for r in rows)
    patch_cases = [r for r in ran if r.get("patch_selectionne")]

    pipe1 = [r.get("rang_pipeline") for r in loc]
    bm25_1 = [r.get("rang_bm25") for r in loc]
    p5 = _acc(pipe1, 5)
    b5 = _acc(bm25_1, 5)
    b_ct = sum(1 for p, b in zip(p5, b5, strict=True) if p and not b)
    c_bp = sum(1 for p, b in zip(p5, b5, strict=True) if b and not p)

    secs = [r["secondes"] for r in rows if r.get("secondes") is not None]
    by_op: dict[str, dict] = {}
    for op in sorted({r.get("operator", "?") for r in rows}):
        sub = [r for r in ran if r.get("operator") == op]
        by_op[op] = {
            "cas": len(sub),
            "reproduit": sum(bool(r.get("reproduit")) for r in sub),
            "correction": sum(bool(r.get("correction")) for r in sub),
        }

    result = {
        "perimetre": {
            "cas_geles": n,
            "par_depot": dict(
                sorted(
                    __import__("collections")
                    .Counter(r.get("library", "boltons") for r in rows)
                    .items()
                )
            ),
            "statuts": {
                "ok": len(ran),
                "timeout": timeouts,
                "erreur": errors,
                "non_lance": not_run,
            },
            "limite": "pilote de N cas, majoritairement un seul dépôt : intervalles larges",
        },
        "reproduction": _ci([bool(r.get("reproduit")) for r in ran]),
        "localisation_cas_reproduits": {
            "n": len(loc),
            "acc1_pipeline": _ci(_acc(pipe1, 1)),
            "acc1_bm25": _ci(_acc(bm25_1, 1)),
            "acc5_pipeline": _ci(p5),
            "acc5_bm25": _ci(b5),
            "mcnemar_acc5_p": round(mcnemar_exact(b_ct, c_bp), 4),
            "discordants": {"pipeline_seul": b_ct, "bm25_seul": c_bp},
        },
        "patch": {
            "patch_selectionne": _ci([bool(r.get("patch_selectionne")) for r in ran]),
            "correction_parmi_cas_avec_patch": _ci(
                [bool(r.get("correction")) for r in patch_cases]
            ),
            "correction_sur_tous_les_cas": _ci([bool(r.get("correction")) for r in rows]),
        },
        # Patchs retenus, comptés à part selon la vérification par reproduction.
        "patch_detail": {
            "avec_patch": len([r for r in ran if r.get("patch_selectionne")]),
            "verifie_par_reproduction": _ci(
                [
                    _statut(r) == "vérifié par reproduction"
                    for r in ran
                    if r.get("patch_selectionne")
                ]
            ),
            "NON_VERIFIE_par_reproduction": _ci(
                [_statut(r) == STATUT_NON_VERIFIE for r in ran if r.get("patch_selectionne")]
            ),
            "correction_si_verifie": _ci(
                [bool(r.get("correction")) for r in ran if _statut(r) == "vérifié par reproduction"]
            ),
            "correction_si_NON_VERIFIE": _ci(
                [bool(r.get("correction")) for r in ran if _statut(r) == STATUT_NON_VERIFIE]
            ),
        },
        "duree_secondes": {
            "mediane": round(statistics.median(secs), 1) if secs else None,
            "moyenne": round(statistics.mean(secs), 1) if secs else None,
        },
        "ventilation_operateur": by_op,
        "cas": [
            {
                k: r.get(k)
                for k in (
                    "case",
                    "status",
                    "graph_status",
                    "reproduit",
                    "rang_pipeline",
                    "rang_bm25",
                    "patch_selectionne",
                    "statut_patch",
                    "correction",
                    "operator",
                    "function",
                    "secondes",
                    "detail",
                )
            }
            for r in rows
        ],
    }
    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )

    def pct(d: dict) -> str:
        if not d.get("n"):
            return "n/a"
        return f"{d['k']}/{d['n']} = {d['taux']:.0%} [IC95 {d['ic95'][0]:.0%} ; {d['ic95'][1]:.0%}]"

    md = [
        "# L4 : pilote synthétique (boltons, 15 cas figés)",
        "",
        f"- Cas figés : {n} ; statuts : {result['perimetre']['statuts']}",
        f"- Reproduction : {pct(result['reproduction'])}",
        f"- Acc@1 pipeline : {pct(result['localisation_cas_reproduits']['acc1_pipeline'])}",
        f"- Acc@1 BM25 : {pct(result['localisation_cas_reproduits']['acc1_bm25'])}",
        f"- Acc@5 pipeline : {pct(result['localisation_cas_reproduits']['acc5_pipeline'])}",
        f"- Acc@5 BM25 : {pct(result['localisation_cas_reproduits']['acc5_bm25'])}",
        "- McNemar Acc@5 (pipeline contre BM25) : "
        f"p = {result['localisation_cas_reproduits']['mcnemar_acc5_p']}",
        f"- Patch sélectionné : {pct(result['patch']['patch_selectionne'])}",
        "- Correction parmi les cas avec patch : "
        f"{pct(result['patch']['correction_parmi_cas_avec_patch'])}",
        f"- Patchs retenus : {result['patch_detail']['avec_patch']} ; vérifiés par reproduction : "
        f"{pct(result['patch_detail']['verifie_par_reproduction'])}",
        f"- Patchs NON VÉRIFIÉS par reproduction (comptés à part) : "
        f"{pct(result['patch_detail']['NON_VERIFIE_par_reproduction'])}",
        f"- Correction si vérifié : {pct(result['patch_detail']['correction_si_verifie'])} ; "
        f"si NON VÉRIFIÉ : {pct(result['patch_detail']['correction_si_NON_VERIFIE'])}",
        f"- Durée médiane par cas : {result['duree_secondes']['mediane']} s",
        "",
        "| cas | statut | reproduit | rang pipeline | rang BM25 | patch | statut du patch "
        "| correction | opérateur |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in result["cas"]:
        md.append(
            f"| {r['case']} | {r['status']} | {r['reproduit']} | {r['rang_pipeline']} | "
            f"{r['rang_bm25']} | {r['patch_selectionne']} | {_statut(r)} | "
            f"{r['correction']} | {r['operator']} |"
        )
    md += ["", "Limite : " + result["perimetre"]["limite"] + "."]
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
