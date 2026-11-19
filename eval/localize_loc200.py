"""K1 : mesure de localisation sur 200 tâches anciennes, variantes v1 et v4, REPRENABLE.

Principes :
- Tirage (graine 42) : eval/sets/loc200.txt (hash SHA-256 écrit). Tâches anciennes (< 2025-10-01),
  hors les 4 ensembles figés.
- Progression : une ligne JSONL par tâche dans eval/results/loc200_progress.jsonl, écrite dès la
  fin de la tâche. Relance : les tâches déjà présentes sont sautées.
- Règle de taille (fixée avant de voir les résultats restants) : si le commit de base contient
  plus de MAX_PY_FILES fichiers .py, la tâche est marquée « exclue (taille) » : pas d'indexation,
  pas de remplacement. Pour les tâches déjà mesurées, le nombre de .py est lu dans l'arbre git du
  commit (API GitHub), ce qui équivaut au décompte après checkout.
- Garde-fou disque : si l'espace libre passe sous MIN_FREE_GB avant un clone, arrêt propre.
- Cache d'index propre à chaque dépôt, supprimé après sa dernière tâche.
- Statistiques : Acc@1, Acc@5, MRR, IC 95 % bootstrap, McNemar exact sur Acc@5 (v1 vs v4).

Usage :
  uv run python -m eval.localize_loc200 run        # reprend la mesure
  uv run python -m eval.localize_loc200 stats      # calcule les statistiques
"""

from __future__ import annotations

import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from eval.inventory import REPO_ROOT, SEED, SETS_DIR, load_pool, sample, sha256_bytes, write_ids
from eval.localize_bm25 import (
    _reason,
    checkout,
    clone_light,
    evaluate,
    load_tasks,
)

from autodebug.config import DATA_DIR
from autodebug.indexer import RepoIndex

N_TASKS = 200
OLD_BEFORE = date(2025, 10, 1)
SET_FILE = SETS_DIR / "loc200.txt"
RESULTS_DIR = REPO_ROOT / "eval" / "results"
PROGRESS = RESULTS_DIR / "loc200_progress.jsonl"
CLONES_DIR = DATA_DIR / "clones"
CACHE_ROOT = DATA_DIR / "cache" / "loc200"
MAX_PY_FILES = 3000
MIN_FREE_GB = 3.0
N_BOOT = 10_000
ALPHA = 0.05
K1_LOG = Path(
    r"C:\Users\User\AppData\Local\Temp\claude\ea0c191ada17fc40"
    r"\a027ca33-06d3-43c3-a469-4e8bea3f271b\tasks\b08w04cjr.output"
)
LOG_LINE = re.compile(r"^([A-Za-z0-9_.\-]+__[^:\s]+): v1=(\S+) v4=(\S+)\s*$")


def _force_rm(path: Path) -> None:
    """Supprime un dossier même avec chemins longs (> 260 car.) : shutil, puis robocopy /MIR.
    N'échoue jamais : un nettoyage incomplet est signalé, il n'interrompt pas la mesure."""
    if not path.exists():
        return
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():
        empty = path.parent / "_vide_pour_suppression"
        empty.mkdir(exist_ok=True)
        subprocess.run(
            ["robocopy", str(empty), str(path), "/MIR", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"],
            capture_output=True,
        )
        shutil.rmtree(path, ignore_errors=True)
        shutil.rmtree(empty, ignore_errors=True)
    if path.exists():
        print(f"[{_ts()}] ATTENTION : nettoyage incomplet de {path}", flush=True)


def free_gb() -> float:
    return shutil.disk_usage(REPO_ROOT).free / 1024**3


def _ts() -> str:
    return time.strftime("%H:%M:%S")


def _metrics(rank: int | None) -> dict[str, Any]:
    return {
        "rank": rank,
        "acc1": rank is not None and rank <= 1,
        "acc5": rank is not None and rank <= 5,
        "rr": (1.0 / rank) if rank else 0.0,
    }


# ---------- tirage ----------


def frozen_ids() -> set[str]:
    ids: set[str] = set()
    for name in ("tuning.txt", "final.txt", "compare.txt", "ablation.txt"):
        ids.update((SETS_DIR / name).read_text(encoding="utf-8").split())
    return ids


def ensure_set(pool) -> list[str]:
    """Écrit loc200.txt si absent ; si présent, vérifie qu'il correspond au tirage recalculé."""
    excluded = frozen_ids()
    candidates = [t for t in pool if t.created < OLD_BEFORE and t.instance_id not in excluded]
    chosen = sample(candidates, N_TASKS, seed=SEED)
    ids = [t.instance_id for t in chosen]
    body = ("\n".join(ids) + "\n").encode("utf-8")
    if SET_FILE.exists():
        if SET_FILE.read_bytes() != body:
            raise RuntimeError("loc200.txt existe et ne correspond pas au tirage : arrêt")
    else:
        write_ids(SET_FILE, chosen)
    return ids


# ---------- progression ----------


def read_progress() -> dict[str, dict[str, Any]]:
    if not PROGRESS.exists():
        return {}
    rows = [json.loads(x) for x in PROGRESS.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {r["instance_id"]: r for r in rows}


def append_progress(row: dict[str, Any]) -> None:
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def recover_from_log(known: dict[str, dict[str, Any]], repos: dict[str, str]) -> int:
    """Reprend les résultats déjà imprimés par K1 (sortie du processus arrêté)."""
    if not K1_LOG.exists():
        return 0
    added = 0
    for line in K1_LOG.read_text(encoding="utf-8").splitlines():
        m = LOG_LINE.match(line.strip())
        if not m or m.group(1) in known:
            continue
        tid = m.group(1)
        r1 = None if m.group(2) == "None" else int(m.group(2))
        r4 = None if m.group(3) == "None" else int(m.group(3))
        row = {
            "instance_id": tid,
            "repo": repos.get(tid, ""),
            "status": "mesuree",
            "source": "sortie K1 recuperee",
            "py_files": None,
            "v1": _metrics(r1),
            "v4": _metrics(r4),
        }
        append_progress(row)
        known[tid] = row
        added += 1
    return added


# ---------- règle de taille ----------


def py_count_from_github(repo: str, sha: str) -> int | None:
    """Nombre de fichiers .py dans l'arbre git du commit (API GitHub, sans clone)."""
    cmd = [
        "gh",
        "api",
        f"repos/{repo}/git/trees/{sha}?recursive=1",
        "--jq",
        '[.tree[] | select(.type == "blob" and (.path | endswith(".py")))] | length',
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        return None
    try:
        return int(out.stdout.strip())
    except ValueError:
        return None


def annotate_sizes(known: dict[str, dict[str, Any]], tasks: dict[str, dict[str, Any]]) -> None:
    """Applique la règle de taille aux tâches déjà mesurées (lecture de l'arbre git)."""
    todo = [k for k, r in known.items() if r.get("py_files") is None]
    for n, tid in enumerate(todo, 1):
        count = py_count_from_github(tasks[tid]["repo"], tasks[tid]["base_commit"])
        row = known[tid]
        row["py_files"] = count
        if count is not None and count > MAX_PY_FILES:
            row["status"] = "exclue (taille)"
            row["note"] = f"{count} fichiers .py > {MAX_PY_FILES} (rétroactif, mesure déjà faite)"
        print(f"[{_ts()}] taille {n}/{len(todo)} {tid}: {count} .py", flush=True)
    # réécriture complète : le fichier reflète l'état corrigé
    PROGRESS.write_text("", encoding="utf-8")
    for r in known.values():
        append_progress(r)


# ---------- mesure ----------


def run() -> None:
    pool, _, _ = load_pool()
    ids = ensure_set(pool)
    tasks = load_tasks(ids)
    repos = {t: tasks[t]["repo"] for t in ids}
    known = read_progress()
    recovered = recover_from_log(known, repos)
    if recovered:
        print(f"[{_ts()}] {recovered} résultats récupérés depuis la sortie K1", flush=True)
    annotate_sizes(known, tasks)

    pending = [t for t in ids if t not in known]
    by_repo: dict[str, list[str]] = defaultdict(list)
    for tid in pending:
        by_repo[tasks[tid]["repo"]].append(tid)
    total = len(ids)
    done = total - len(pending)
    durations: list[float] = []
    print(f"[{_ts()}] {done}/{total} déjà présentes ; {len(pending)} à mesurer", flush=True)

    for repo, tids in by_repo.items():
        slug = repo.replace("/", "__")
        clone = CLONES_DIR / slug
        cache = CACHE_ROOT / slug
        if free_gb() < MIN_FREE_GB:
            print(
                f"[{_ts()}] ARRÊT DISQUE : {free_gb():.2f} Go libres < {MIN_FREE_GB} Go. "
                f"Progression sauvegardée ({done}/{total}).",
                flush=True,
            )
            sys.exit(3)
        try:
            clone_light(repo, clone)
            for tid in tids:
                t0 = time.perf_counter()
                task = tasks[tid]
                checkout(clone, task["base_commit"])
                n_py = sum(1 for _ in clone.rglob("*.py") if ".git" not in _.parts)
                if n_py > MAX_PY_FILES:
                    row = {
                        "instance_id": tid,
                        "repo": repo,
                        "status": "exclue (taille)",
                        "py_files": n_py,
                        "note": "règle de taille, sans indexation",
                    }
                else:
                    idx_v1 = RepoIndex(clone, cache_dir=cache, exclude_tests=False)
                    idx_v1.build()
                    r1 = evaluate(idx_v1, task)["best_rank"]
                    idx_v4 = RepoIndex(clone, cache_dir=cache, exclude_tests=True)
                    idx_v4.build()
                    r4 = evaluate(idx_v4, task)["best_rank"]
                    row = {
                        "instance_id": tid,
                        "repo": repo,
                        "status": "mesuree",
                        "source": "run reprenable",
                        "py_files": n_py,
                        "v1": _metrics(r1),
                        "v4": _metrics(r4),
                    }
                append_progress(row)
                done += 1
                dt = time.perf_counter() - t0
                durations.append(dt)
                eta = (total - done) * (sum(durations) / len(durations))
                print(
                    f"[{_ts()}] {done}/{total} {tid} : {row['status']} "
                    f"(v1={row.get('v1', {}).get('rank')} v4={row.get('v4', {}).get('rank')}) "
                    f"{dt:.1f} s ; reste ~{eta / 60:.1f} min",
                    flush=True,
                )
        except Exception as exc:  # consigné, la reprise la retentera
            print(f"[{_ts()}] ECHEC dépôt {repo} : {_reason(str(exc))}", flush=True)
        finally:
            _force_rm(clone)
            _force_rm(cache)
    print(f"[{_ts()}] fin : {done}/{total}", flush=True)


# ---------- statistiques ----------


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def bootstrap_ci(values: list[float]) -> tuple[float, float, float]:
    rng = random.Random(SEED)
    n = len(values)
    means = sorted(_mean([values[rng.randrange(n)] for _ in range(n)]) for _ in range(N_BOOT))
    return _mean(values), means[int((ALPHA / 2) * N_BOOT)], means[int((1 - ALPHA / 2) * N_BOOT) - 1]


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) * 0.5**n
    return min(1.0, 2 * tail)


def stats_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"n": len(rows)}
    if not rows:
        return out
    for variant in ("v1", "v4"):
        for name, key in (("acc1", "acc1"), ("acc5", "acc5"), ("mrr", "rr")):
            vals = [float(r[variant][key]) for r in rows]
            mean, lo, hi = bootstrap_ci(vals)
            out[f"{variant}_{name}"] = {
                "valeur": round(mean, 4),
                "ic95": [round(lo, 4), round(hi, 4)],
            }
    b = sum(1 for r in rows if r["v1"]["acc5"] and not r["v4"]["acc5"])
    c = sum(1 for r in rows if r["v4"]["acc5"] and not r["v1"]["acc5"])
    p = mcnemar_exact(b, c)
    out["mcnemar_acc5"] = {
        "v1_seul": b,
        "v4_seul": c,
        "p_bilateral": round(p, 4),
        "significatif": p < ALPHA,
    }
    return out


def stats() -> None:
    known = read_progress()
    measured = [r for r in known.values() if r["status"] == "mesuree"]
    excluded = [r for r in known.values() if r["status"] != "mesuree"]
    # « avec » : toutes les tâches qui ont des chiffres (y compris exclues après mesure) ;
    # « sans » : uniquement celles retenues par la règle de taille (status mesuree).
    with_numbers = [r for r in known.values() if "v1" in r and "v4" in r]
    report = {
        "ensemble_sha256": sha256_bytes(SET_FILE.read_bytes()),
        "tirees": N_TASKS,
        "presentes_dans_progression": len(known),
        "retenues_par_regle_taille": len(measured),
        "exclues_taille": {
            "nombre": len(excluded),
            "seuil_py": MAX_PY_FILES,
            "ids": sorted(r["instance_id"] for r in excluded),
        },
        "avec_les_exclues_ayant_des_chiffres": {
            "n": len(with_numbers),
            **stats_block(with_numbers),
        },
        "sans_les_exclues": {"n": len(measured), **stats_block(measured)},
    }
    out = RESULTS_DIR / "localize_bm25_loc200_resume.json"
    out.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"
    if mode == "run":
        run()
    elif mode == "stats":
        stats()
    else:
        raise SystemExit("mode inconnu : run | stats")
