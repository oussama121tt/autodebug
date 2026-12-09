"""F4 : compare deux configurations d'A1 sur dev_easy, par paires (McNemar exact, Wilson 95 %).

Chaque configuration a son dossier de checkpoints ``eval/results/dev_easy_f3_<config>/`` (une nuit).
La comparaison porte sur les tâches présentes et à environnement valide dans les DEUX dossiers
(« paires »). Mesures : résolu strict et ajusté (règles de ``eval.e4_report``), reproduction,
Acc@5 fichier et fonction. ``non mesuré`` quand une mesure manque : jamais un 0 inventé.

Ensemble de développement : à ne pas citer comme évaluation.

Usage : python -m eval.compare_nuits <config_A> <config_B>
        ex. python -m eval.compare_nuits aucune secours,fenetres
Sortie : eval/results/compare_<A>_vs_<B>.json et .md (A = référence, B = variante).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from eval.e4_report import mcnemar_exact, wilson

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
MENTION = "ENSEMBLE DE DÉVELOPPEMENT (dev_easy.txt) : chiffres de réglage, pas une évaluation."


def tag(config: str) -> str:
    return config.replace(",", "+")


def load(config: str) -> dict[str, dict]:
    d = RES / f"dev_easy_f3_{tag(config)}"
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))}


def _resolu(r: dict, ajuste: bool) -> bool | None:
    ev = r.get("eval_a1")
    if not ev:
        return None
    return bool(ev.get("resolu_ajuste", ev.get("resolu")) if ajuste else ev.get("resolu"))


def _repro(r: dict) -> bool | None:
    a1 = r.get("a1")
    return None if not a1 else bool(a1.get("reproduit"))


def _acc5(r: dict, key: str) -> bool | None:
    loc = r.get("localisation") or {}
    return bool(loc[key]) if key in loc else None


MESURES = {
    "resolu_strict": lambda r: _resolu(r, False),
    "resolu_ajuste": lambda r: _resolu(r, True),
    "reproduction": _repro,
    "acc5_fichier": lambda r: _acc5(r, "a1_acc5_fichier"),
    "acc5_fonction": lambda r: _acc5(r, "a1_acc5_fonction"),
}


def rate(k: int, n: int) -> dict:
    if n == 0:
        return {"k": 0, "n": 0, "taux": "non mesuré"}
    lo, hi = wilson(k, n)
    return {
        "k": k,
        "n": n,
        "taux": f"{100 * k / n:.0f} %",
        "wilson95": [round(lo, 3), round(hi, 3)],
    }


def compare(a: dict[str, dict], b: dict[str, dict]) -> dict:
    ids = sorted(
        i for i in set(a) & set(b) if not a[i].get("env_invalide") and not b[i].get("env_invalide")
    )
    out: dict = {"paires": len(ids), "taches": ids, "mesures": {}}
    for name, f in MESURES.items():
        pairs = [(f(a[i]), f(b[i])) for i in ids]
        ok = [(x, y) for x, y in pairs if x is not None and y is not None]
        only_a = sum(x and not y for x, y in ok)  # réussi par A seulement
        only_b = sum(y and not x for x, y in ok)  # réussi par B seulement
        out["mesures"][name] = {
            "paires_mesurees": len(ok),
            "A": rate(sum(x for x, _ in ok), len(ok)),
            "B": rate(sum(y for _, y in ok), len(ok)),
            "A_seul": only_a,
            "B_seul": only_b,
            "mcnemar_p_exact": round(mcnemar_exact(only_a, only_b), 4) if ok else "non mesuré",
        }
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__)
        return 2
    ca, cb = args
    res = compare(load(ca), load(cb))
    res.update({"A": ca, "B": cb, "mention": MENTION})
    base = f"compare_{tag(ca)}_vs_{tag(cb)}"
    (RES / f"{base}.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    md = [
        f"# A1 `{ca}` (A) contre `{cb}` (B) sur dev_easy",
        "",
        f"> **{MENTION}**",
        "",
        f"Paires (tâches valides dans les deux dossiers) : **{res['paires']}**.",
        "",
        "| Mesure | A | B | A seul | B seul | McNemar p (exact) |",
        "|---|---|---|---|---|---|",
    ]
    for name, m in res["mesures"].items():
        md.append(
            f"| {name} | {m['A']['k']}/{m['A']['n']} | {m['B']['k']}/{m['B']['n']} | "
            f"{m['A_seul']} | {m['B_seul']} | {m['mcnemar_p_exact']} |"
        )
    md += ["", "A seul / B seul = tâches réussies par une configuration et pas par l'autre."]
    (RES / f"{base}.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
