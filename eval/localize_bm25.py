"""Première mesure réelle : localisation au niveau fichier, BM25 seul, sur tuning.txt.

Requête = texte de l'issue. Cible = fichiers .py non-test modifiés par le patch de référence.
Dépôts clonés en mode léger (blob:none, sans checkout), un par un, supprimés après usage.
Métriques : Acc@1, Acc@5, MRR au niveau fichier. Résultats : eval/results/localize_bm25_tuning.json.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from eval.inventory import (
    LEADERBOARD_FILES,
    LEADERBOARD_REPO,
    LEADERBOARD_REV,
    LIVE_FILES,
    LIVE_REPO,
    LIVE_REV,
    REBENCH_FILES,
    REBENCH_REPO,
    REBENCH_REV,
    REPO_ROOT,
    SETS_DIR,
    download,
    load_rows,
)

from autodebug.config import DATA_DIR, index_cache_dir
from autodebug.indexer import RepoIndex
from autodebug.indexer.symbols import is_test_path

RESULTS_DIR = REPO_ROOT / "eval" / "results"
RESULTS_FILE = RESULTS_DIR / "localize_bm25_tuning.json"
CLONES_DIR = DATA_DIR / "clones"
PATCH_FILE_RE = re.compile(r"^diff --git a/(\S+) b/", re.MULTILINE)
TOP_EXAMPLES = 3


def gold_files(patch: str) -> list[str]:
    """Fichiers .py non-test modifiés par le patch de référence."""
    files = PATCH_FILE_RE.findall(patch or "")
    return sorted({f for f in files if f.endswith(".py") and not is_test_path(f)})


def load_tasks(ids: list[str]) -> dict[str, dict[str, Any]]:
    """Charge les champs utiles depuis les parquets locaux (aucun téléchargement de données)."""
    wanted = set(ids)
    columns = ["instance_id", "repo", "base_commit", "patch", "problem_statement"]
    sources = [
        (REBENCH_REPO, REBENCH_REV, REBENCH_FILES),
        (LIVE_REPO, LIVE_REV, LIVE_FILES),
        (LEADERBOARD_REPO, LEADERBOARD_REV, LEADERBOARD_FILES),
    ]
    found: dict[str, dict[str, Any]] = {}
    for repo, rev, files in sources:
        for path in download(repo, rev, files):
            for row in load_rows(path, columns):
                if row["instance_id"] in wanted and row["instance_id"] not in found:
                    found[row["instance_id"]] = row
    return found


def _rm_tree(path: Path) -> None:
    def _retry(func, p, _exc):  # fichiers git en lecture seule sous Windows
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onerror=_retry)


def _git(args: list[str], cwd: Path | None = None) -> None:
    cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", *args]
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True)


def clone_light(repo: str, dst: Path) -> None:
    """Clone sans blobs ni checkout : seuls les objets du commit demandé seront téléchargés."""
    _rm_tree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    _git(
        ["clone", "--filter=blob:none", "--no-checkout", f"https://github.com/{repo}.git", str(dst)]
    )


def checkout(dst: Path, commit: str) -> None:
    _git(["checkout", "-q", "-f", commit], cwd=dst)


def file_ranking(index: RepoIndex, query: str) -> dict[str, int]:
    """Rang (1 = meilleur) de chaque fichier non-test, au meilleur score de ses symboles."""
    results = index.search(query, k=max(1, len(index.symbols)))
    ranks: dict[str, int] = {}
    for sym, _score in results:
        if sym.is_test or sym.file in ranks:
            continue
        ranks[sym.file] = len(ranks) + 1
    return ranks


def evaluate(index: RepoIndex, task: dict[str, Any]) -> dict[str, Any]:
    gold = gold_files(task["patch"])
    query = task["problem_statement"] or ""
    ranks = file_ranking(index, query)
    gold_ranks = [ranks[g] for g in gold if g in ranks]
    best = min(gold_ranks) if gold_ranks else None
    indexed = {s.file for s in index.symbols.values()}
    if best is None:
        reason = (
            "cible non classee (score nul)"
            if any(g in indexed for g in gold)
            else "cible sans symbole indexe"
        )
    else:
        reason = None
    top = [
        {"file": s.file, "line": s.start_line, "signature": s.signature}
        for s, _ in index.search(query, k=TOP_EXAMPLES)
    ]
    return {
        "gold": gold,
        "best_rank": best,
        "acc1": best is not None and best <= 1,
        "acc5": best is not None and best <= 5,
        "rr": (1.0 / best) if best else 0.0,
        "miss_reason": reason,
        "top_examples": top,
    }


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    misses: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["miss_reason"]:
            misses[r["miss_reason"]] += 1
    return {
        "n": n,
        "acc1": round(sum(r["acc1"] for r in rows) / n, 4) if n else None,
        "acc5": round(sum(r["acc5"] for r in rows) / n, 4) if n else None,
        "mrr": round(sum(r["rr"] for r in rows) / n, 4) if n else None,
        "echecs_par_raison": dict(misses),
    }


def run(
    results_file: Path = RESULTS_FILE,
    *,
    module_fallback: bool = False,
    exclude_tests: bool = False,
) -> dict[str, Any]:
    ids = [line.strip() for line in (SETS_DIR / "tuning.txt").read_text(encoding="utf-8").split()]
    tasks = load_tasks(ids)
    by_repo: dict[str, list[str]] = defaultdict(list)
    for tid in ids:
        by_repo[tasks[tid]["repo"]].append(tid)

    rows: list[dict[str, Any]] = []
    repos: list[dict[str, Any]] = []
    unmeasured: list[dict[str, Any]] = []
    for repo, tids in by_repo.items():
        clone = CLONES_DIR / repo.replace("/", "__")
        info: dict[str, Any] = {"repo": repo, "taches": len(tids)}
        try:
            t0 = time.perf_counter()
            clone_light(repo, clone)
            info["clone_s"] = round(time.perf_counter() - t0, 2)
            for tid in tids:
                task = tasks[tid]
                checkout(clone, task["base_commit"])
                started = time.perf_counter()
                index = RepoIndex(
                    clone,
                    cache_dir=index_cache_dir(),
                    module_fallback=module_fallback,
                    exclude_tests=exclude_tests,
                )
                stats = index.build()
                result = evaluate(index, task)
                elapsed = round(time.perf_counter() - started, 3)
                info.setdefault("symboles", stats.symbols)
                info.setdefault("fichiers", stats.files)
                info.setdefault("index_s", []).append(stats.seconds)
                rows.append({"instance_id": tid, "repo": repo, "temps_s": elapsed, **result})
                print(f"{tid}: rang={result['best_rank']} ({elapsed} s)", flush=True)
        except subprocess.CalledProcessError as exc:
            info["erreur"] = (exc.stderr or str(exc)).strip()[-300:]
            print(f"ECHEC dépôt {repo} : {info['erreur']}", flush=True)
            unmeasured.append(
                {
                    "repo": repo,
                    "instance_ids": tids,
                    "raison": _reason(info["erreur"]),
                }
            )
        finally:
            _rm_tree(clone)
        repos.append(info)

    examples = [
        {
            "instance_id": r["instance_id"],
            "requete": tasks[r["instance_id"]]["problem_statement"][:160],
            "top": r["top_examples"],
        }
        for r in rows[:TOP_EXAMPLES]
    ]
    report = {
        "methode": (
            "BM25 seul, niveau fichier ; requete = texte de l'issue ; "
            "cible = .py non-test du patch de reference"
        ),
        "ensemble": "tuning.txt",
        "agregat": aggregate(rows),
        "non_mesurees": unmeasured,
        "depots": repos,
        "exemples_requetes": examples,
        "taches": rows,
    }
    results_file.parent.mkdir(parents=True, exist_ok=True)
    results_file.write_bytes(
        (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    return report


def _reason(stderr: str) -> str:
    if "Repository not found" in stderr:
        return "depot introuvable sur GitHub (« Repository not found »)"
    return "echec de clonage : " + stderr.splitlines()[-1] if stderr else "echec de clonage"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Mesure BM25 niveau fichier sur tuning.txt")
    parser.add_argument(
        "--out", required=True, help="suffixe du fichier de résultats (ex. v3) ; obligatoire"
    )
    parser.add_argument(
        "--module-fallback",
        action="store_true",
        help="variante v3 : pseudo-symbole module seulement pour les fichiers sans autre symbole",
    )
    parser.add_argument(
        "--keep-tests",
        action="store_true",
        help="ancien comportement (v1/v3) : tests gardés dans l'index. Défaut = v4 (tests exclus)",
    )
    args = parser.parse_args()
    target = RESULTS_DIR / f"localize_bm25_tuning_{args.out}.json"
    out = run(
        target,
        module_fallback=args.module_fallback,
        exclude_tests=not args.keep_tests,
    )
    print(json.dumps(out["agregat"], indent=2, ensure_ascii=False))
