"""E4 : rapport A0 contre A1 à partir des checkpoints eval/results/tuning_a0_a1/<tâche>.json.

Sorties : eval/results/tuning_a0_a1.json et eval/results/tuning_a0_a1.md.
- Taux résolu A0 et A1, IC 95 % de Wilson, test de McNemar exact (paires discordantes).
- Taux de reproduction d'A1 ; Acc@5 fichier et fonction d'A1 contre BM25 ; durées ;
  première cause d'échec d'A1 par tâche.
Dénominateur principal : tâches dont l'environnement est valide (référence résolue, vide non
résolu). Les tâches à environnement invalide sont listées à part.
« Chiffres optimistes : ensemble de développement (tuning.txt). »
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SET_FILE = ROOT / "eval" / "sets" / "tuning.txt"
CK = ROOT / "eval" / "results" / "tuning_a0_a1"
OUT_JSON = ROOT / "eval" / "results" / "tuning_a0_a1.json"
OUT_MD = ROOT / "eval" / "results" / "tuning_a0_a1.md"
MENTION = (
    "Chiffres optimistes : ensemble de développement (tuning.txt), utilisé pour la mise au point."
)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def mcnemar_exact(b: int, c: int) -> float:
    """p bilatéral exact (binomial, p = 0,5) sur les paires discordantes b et c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def rate(k: int, n: int) -> str:
    if n == 0:
        return "non mesuré (0 tâche)"
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.0f} % [IC95 {100 * lo:.0f} ; {100 * hi:.0f} %]"


NON_LANCE: dict[str, str] = {}


def main() -> int:
    from eval.swe_harness import load_task

    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    for i in ids:
        try:
            load_task(i)
        except KeyError:
            NON_LANCE[i] = "non lancée (absente des jeux locaux)"
    recs = {}
    for i in ids:
        f = CK / f"{i}.json"
        if f.exists():
            recs[i] = json.loads(f.read_text(encoding="utf-8"))
    valid = [r for r in recs.values() if not r.get("env_invalide")]
    invalid = [r for r in recs.values() if r.get("env_invalide")]
    n = len(valid)

    def strict_ok(r: dict) -> bool:  # ancien checkpoint sans la clé : valide = strict
        return bool(r.get("env_strict_valide", not r.get("env_invalide")))

    def res(r: dict, kind: str, ajuste: bool) -> bool:
        ev = r.get(f"eval_{kind}", {})
        return bool(ev.get("resolu_ajuste", ev.get("resolu")) if ajuste else ev.get("resolu"))

    def bloc(rs: list[dict], ajuste: bool) -> dict:
        x0 = [res(r, "a0", ajuste) for r in rs]
        x1 = [res(r, "a1", ajuste) for r in rs]
        b_ = sum(u and not v for u, v in zip(x0, x1, strict=True))
        c_ = sum(v and not u for u, v in zip(x0, x1, strict=True))
        return {
            "n": len(rs),
            "resolu_a0": rate(sum(x0), len(rs)),
            "resolu_a1": rate(sum(x1), len(rs)),
            "mcnemar": {"a0_seul": b_, "a1_seul": c_, "p_exact": round(mcnemar_exact(b_, c_), 4)},
        }

    strict_set = [r for r in valid if strict_ok(r)]
    regle_stricte = bloc(strict_set, ajuste=False)
    regle_ajustee = bloc(valid, ajuste=True)
    b = regle_stricte["mcnemar"]["a0_seul"]
    c = regle_stricte["mcnemar"]["a1_seul"]
    repro = sum(bool(r.get("a1", {}).get("reproduit")) for r in valid)
    loc = [r.get("localisation") or {} for r in valid]
    locm = [x for x in loc if "a1_acc5_fichier" in x]

    def cnt(key: str) -> int:
        return sum(bool(x.get(key)) for x in locm)

    def durs(kind: str) -> list[float]:
        return [r[kind]["duree_totale_s"] for r in valid if r.get(kind, {}).get("duree_totale_s")]

    def med(v: list[float]) -> str:
        return f"{statistics.median(v):.0f} s (n = {len(v)})" if v else "non mesuré"

    summary = {
        "mention": MENTION,
        "taches_ensemble": len(ids),
        "taches_terminees": len(recs),
        "taches_non_terminees": [i for i in ids if i not in recs],
        "env_valides": n,
        "env_invalides": [r["instance_id"] for r in invalid],
        "regle_stricte": regle_stricte,
        "regle_ajustee": regle_ajustee,
        "reproduction_a1": rate(repro, n),
        "acc5_fichier_a1": rate(cnt("a1_acc5_fichier"), len(locm)),
        "acc5_fichier_bm25": rate(cnt("bm25_acc5_fichier"), len(locm)),
        "acc5_fonction_a1": rate(cnt("a1_acc5_fonction"), len(locm)),
        "acc5_fonction_bm25": rate(cnt("bm25_acc5_fonction"), len(locm)),
        "duree_mediane_a0": med(durs("a0")),
        "duree_mediane_a1": med(durs("a1")),
        "duree_mediane_tache": med(
            [r["duree_tache_s"] for r in recs.values() if r.get("duree_tache_s")]
        ),
    }
    rows = []
    for i in ids:
        r = recs.get(i)
        if r is None:
            rows.append({"tache": i, "etat": NON_LANCE.get(i, "non terminée")})
            continue
        rows.append(
            {
                "tache": i,
                "env_valide": not r.get("env_invalide"),
                "env_strict": strict_ok(r),
                "a0_resolu": r.get("eval_a0", {}).get("resolu"),
                "a1_resolu": r.get("eval_a1", {}).get("resolu"),
                "a0_resolu_ajuste": r.get("eval_a0", {}).get("resolu_ajuste"),
                "a1_resolu_ajuste": r.get("eval_a1", {}).get("resolu_ajuste"),
                "n_p2p_exclus": (r.get("controle") or {}).get("n_p2p_exclus"),
                "a1_reproduit": r.get("a1", {}).get("reproduit"),
                "a1_acc5_fichier": (r.get("localisation") or {}).get("a1_acc5_fichier"),
                "bm25_acc5_fichier": (r.get("localisation") or {}).get("bm25_acc5_fichier"),
                "a0_s": r.get("a0", {}).get("duree_totale_s"),
                "a1_s": r.get("a1", {}).get("duree_totale_s"),
                "cause_a1": r.get("cause_a1"),
                "controle": r.get("controle"),
                "erreur_infra": r.get("erreur_infra"),
            }
        )
    OUT_JSON.write_text(
        json.dumps({"resume": summary, "taches": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
        newline="\n",
    )
    md = [
        "# E4 — A0 (mini-swe-agent) contre A1 (autodebug), tuning.txt, Qwen3.5-9B",
        "",
        f"> **{MENTION}**",
        "",
        f"Tâches terminées : {len(recs)}/{len(ids)}. Environnement valide : {n} "
        f"(dont {len(strict_set)} au sens strict). Environnement invalide : {len(invalid)}"
        + (f" ({', '.join(summary['env_invalides'])})" if invalid else "")
        + ".",
        "",
        "- **Règle stricte** (demandée) : patch + test_patch, tous les FAIL_TO_PASS et tous les "
        "PASS_TO_PASS passent ; tâches où le patch de référence passe tout.",
        "- **Règle ajustée** : tous les FAIL_TO_PASS, et les PASS_TO_PASS qui passent avec la "
        "référence dans cet environnement (les autres, sensibles à l'environnement, sont exclus) ; "
        "tâches où la référence passe tous les FAIL_TO_PASS. Le patch vide ne doit résoudre sous "
        "aucune des deux règles.",
        "",
        "| Mesure | Valeur |",
        "|---|---|",
        f"| Résolu A0, règle stricte (n = {regle_stricte['n']}) | {regle_stricte['resolu_a0']} |",
        f"| Résolu A1, règle stricte | {regle_stricte['resolu_a1']} |",
        f"| McNemar exact, stricte (A0 seul / A1 seul) | {b} / {c}, "
        f"p = {regle_stricte['mcnemar']['p_exact']} |",
        f"| Résolu A0, règle ajustée (n = {regle_ajustee['n']}) | {regle_ajustee['resolu_a0']} |",
        f"| Résolu A1, règle ajustée | {regle_ajustee['resolu_a1']} |",
        f"| McNemar exact, ajustée (A0 seul / A1 seul) | {regle_ajustee['mcnemar']['a0_seul']} / "
        f"{regle_ajustee['mcnemar']['a1_seul']}, p = {regle_ajustee['mcnemar']['p_exact']} |",
        f"| Reproduction A1 | {summary['reproduction_a1']} |",
        f"| Acc@5 fichier A1 / BM25 | {summary['acc5_fichier_a1']} / "
        f"{summary['acc5_fichier_bm25']} |",
        f"| Acc@5 fonction A1 / BM25 | {summary['acc5_fonction_a1']} / "
        f"{summary['acc5_fonction_bm25']} |",
        f"| Durée médiane A0 (installation + agent) | {summary['duree_mediane_a0']} |",
        f"| Durée médiane A1 (copie + installation + agent) | {summary['duree_mediane_a1']} |",
        f"| Durée médiane par tâche (tout compris) | {summary['duree_mediane_tache']} |",
        "",
        "Acc@5 : sur les tâches à environnement valide ; une tâche sans candidat A1 (reproduction "
        "échouée, arrêt) compte comme un échec pour A1, pas pour BM25.",
        "",
        "## Par tâche",
        "",
        "Env. : « strict » (la référence passe tout), « ajusté (k P2P exclus) », ou invalide. "
        "A0 / A1 : règle stricte, puis ajustée entre parenthèses.",
        "",
        "| Tâche | Env. | A0 | A1 | Repro A1 | Acc@5 fich. A1 / BM25 | A0 s | A1 s | "
        "Première cause (A1) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    def yn(v) -> str:
        return "—" if v is None else ("oui" if v else "non")

    for row in rows:
        if row.get("etat"):
            md.append(f"| {row['tache']} | {row['etat']} | | | | | | | |")
            continue
        if not row["env_valide"]:
            env = "invalide"
        elif row["env_strict"]:
            env = "strict"
        else:
            env = f"ajusté ({row['n_p2p_exclus']} P2P exclus)"

        def both(k: str, row: dict = row) -> str:
            a, b_ = row[f"{k}_resolu"], row[f"{k}_resolu_ajuste"]
            return yn(a) if b_ is None or b_ == a else f"{yn(a)} ({yn(b_)})"

        md.append(
            f"| {row['tache']} | {env} | "
            f"{both('a0')} | {both('a1')} | {yn(row['a1_reproduit'])} | "
            f"{yn(row['a1_acc5_fichier'])} / {yn(row['bm25_acc5_fichier'])} | "
            f"{row['a0_s'] or '—'} | {row['a1_s'] or '—'} | {row['cause_a1']} |"
        )
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md[:20]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
