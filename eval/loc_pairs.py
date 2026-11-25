"""Localisation BM25 v1/v4 sur les 400 paires minées (``eval/sets/mined_pairs.jsonl``).

Requête = titre + corps de l'issue. Cible = fichiers ``.py`` hors tests listés par la PR.
Deux variantes mesurées sur le même commit de base :

- **v1** : symboles seuls, tests laissés dans le corpus BM25 (classement des fichiers
  ignorant les tests, comme ``eval/localize_bm25.py``) ;
- **v4** : tests exclus du corpus BM25 (défaut de la localisation).

Les dépôts sont clonés en mode léger (``--filter=blob:none``), sans checkout complet :
seuls les fichiers ``.py`` sont matérialisés (sparse checkout), puis le clone est supprimé
après usage. Un checkpoint JSONL permet la reprise paire par paire. Le processus et les
commandes Git tournent en priorité basse sous Windows ; un garde-fou disque arrête la mesure
avant de descendre sous le seuil de sécurité.

Commandes ::

    python -m uv run python -m eval.loc_pairs            # mesure + rapport
    python -m uv run python -m eval.loc_pairs --report   # rapport seul (checkpoint existant)
    python -m uv run python -m eval.loc_pairs --check    # contrôle hors ligne du fichier

Résultats : ``eval/results/loc_pairs/`` (checkpoint, JSON agrégé, Markdown).
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import random
import shutil
import stat
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eval.inventory import REPO_ROOT, SETS_DIR

from autodebug.config import DATA_DIR, index_cache_dir
from autodebug.indexer import RepoIndex
from autodebug.indexer.symbols import is_test_path

PAIRS_PATH = SETS_DIR / "mined_pairs.jsonl"
PAIRS_SHA256 = "acfaa08f187fbb5f5280394421c42fea09a5726b68a4b2e6088d4d24145f23b9"
RESULTS_DIR = REPO_ROOT / "eval" / "results" / "loc_pairs"
CHECKPOINT_PATH = RESULTS_DIR / "checkpoint.jsonl"
JSON_PATH = RESULTS_DIR / "loc_pairs.json"
MARKDOWN_PATH = RESULTS_DIR / "loc_pairs.md"
CLONES_DIR = DATA_DIR / "clones_loc_pairs"

SEED = 42
BOOTSTRAP = 2000
# Au-delà, un dépôt est exclu (même règle que loc200 : Azure, 45 045 fichiers .py).
MAX_PY_FILES = 15_000
MAX_CLONE_GB = 8.0
MIN_FREE_GB = 150.0
GIT_TIMEOUT_S = 600

_WINDOWS_LOW_PRIORITY = 0x00004000  # BELOW_NORMAL_PRIORITY_CLASS


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def set_low_priority() -> bool:
    """Passe le processus courant en priorité basse (Windows). Faux ailleurs."""
    if os.name != "nt":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetPriorityClass.restype = ctypes.c_int
        return bool(kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), _WINDOWS_LOW_PRIORITY))
    except (AttributeError, OSError):
        return False


def _creation_flags() -> int:
    return _WINDOWS_LOW_PRIORITY if os.name == "nt" else 0


def _git(args: list[str], cwd: Path | None = None) -> None:
    cmd = [
        "git",
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.longpaths=true",
        "-c",
        "advice.detachedHead=false",
        *args,
    ]
    subprocess.run(
        cmd,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT_S,
        creationflags=_creation_flags(),
    )


def _git_output(args: list[str], cwd: Path | None = None) -> str:
    cmd = ["git", "-c", "core.longpaths=true", *args]
    out = subprocess.run(
        cmd,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT_S,
        creationflags=_creation_flags(),
    )
    return out.stdout


def _rm_tree(path: Path) -> None:
    def _retry(func, p, _exc):  # fichiers git en lecture seule sous Windows
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onerror=_retry)


def _tree_size_gb(path: Path) -> float:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total / (1024**3)


def clone_at(repo: str, commit: str, dst: Path) -> None:
    """Clone minimal du seul commit demandé (arbres et commit, sans blobs).

    GitHub accepte le fetch d'un SHA accessible depuis une branche. En cas d'échec, repli sur
    un clone léger complet (``--filter=blob:none --no-checkout``), puis checkout du commit.
    """
    _rm_tree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://github.com/{repo}.git"
    dst.mkdir(parents=True)
    try:
        _git(["init", "-q"], cwd=dst)
        _git(["remote", "add", "origin", url], cwd=dst)
        _git(
            [
                "-c",
                "protocol.version=2",
                "fetch",
                "--depth",
                "1",
                "--filter=blob:none",
                "--quiet",
                "origin",
                commit,
            ],
            cwd=dst,
        )
        return
    except subprocess.CalledProcessError:
        _rm_tree(dst)
    _git(["clone", "--filter=blob:none", "--no-checkout", "--quiet", url, str(dst)])


def py_file_count(dst: Path, commit: str) -> int:
    """Nombre de fichiers .py du commit, lu depuis les arbres (aucun blob téléchargé)."""
    output = _git_output(["ls-tree", "-r", "--name-only", commit], cwd=dst)
    return sum(1 for line in output.splitlines() if line.endswith(".py"))


def sparse_checkout(dst: Path, commit: str) -> None:
    """Matérialise seulement les .py du commit (les autres blobs ne sont pas téléchargés)."""
    _git(["sparse-checkout", "init", "--no-cone"], cwd=dst)
    patterns = dst / ".git" / "info" / "sparse-checkout"
    patterns.write_text("*.py\n", encoding="utf-8", newline="\n")
    try:
        _git(["checkout", "-q", "-f", commit], cwd=dst)
    except subprocess.CalledProcessError:
        _git(["sparse-checkout", "disable"], cwd=dst)
        _git(["checkout", "-q", "-f", commit], cwd=dst)


def gold_files(pair: dict[str, Any]) -> list[str]:
    """Fichiers .py hors tests cités par la PR ; c'est la cible de la localisation."""
    paths = [str(item.get("path") or "") for item in pair.get("py_files") or []]
    return sorted({p for p in paths if p.endswith(".py") and p and not is_test_path(p)})


def file_ranking(index: RepoIndex, query: str) -> dict[str, int]:
    """Rang (1 = meilleur) de chaque fichier non-test, au meilleur score de ses symboles."""
    results = index.search(query, k=max(1, len(index.symbols)))
    ranks: dict[str, int] = {}
    for sym, _score in results:
        if sym.is_test or sym.file in ranks:
            continue
        ranks[sym.file] = len(ranks) + 1
    return ranks


def evaluate(index: RepoIndex, gold: list[str], query: str) -> dict[str, Any]:
    ranks = file_ranking(index, query)
    gold_ranks = [ranks[g] for g in gold if g in ranks]
    best = min(gold_ranks) if gold_ranks else None
    indexed = {s.file for s in index.symbols.values()}
    if best is None:
        reason = (
            "cible non classée (score nul)"
            if any(g in indexed for g in gold)
            else "cible sans symbole indexé"
        )
    else:
        reason = None
    return {
        "gold": gold,
        "best_rank": best,
        "acc1": best is not None and best <= 1,
        "acc5": best is not None and best <= 5,
        "rr": (1.0 / best) if best else 0.0,
        "miss_reason": reason,
    }


def measure_pair(clone: Path, pair: dict[str, Any], *, use_cache: bool = True) -> dict[str, Any]:
    gold = gold_files(pair)
    query = " ".join(
        part for part in (pair.get("issue_title") or "", pair.get("issue_body") or "") if part
    ).strip()
    variants: dict[str, Any] = {}
    for name, exclude_tests in (("v1", False), ("v4", True)):
        index = RepoIndex(
            clone,
            cache_dir=index_cache_dir() if use_cache else None,
            module_fallback=False,
            exclude_tests=exclude_tests,
        )
        stats = index.build()
        result = evaluate(index, gold, query)
        result["symboles"] = stats.symbols
        result["fichiers"] = stats.files
        result["index_s"] = stats.seconds
        variants[name] = result
    return variants


def _reason_from_error(stderr: str) -> str:
    text = (stderr or "").strip()
    if "Repository not found" in text:
        return "dépôt introuvable sur GitHub (« Repository not found »)"
    last = text.splitlines()[-1] if text else "échec de git"
    return f"échec de clonage : {last}"[-300:]


def read_checkpoint() -> dict[str, dict[str, Any]]:
    done: dict[str, dict[str, Any]] = {}
    if not CHECKPOINT_PATH.exists():
        return done
    with CHECKPOINT_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            done[record["pair_id"]] = record
    return done


def append_checkpoint(record: dict[str, Any]) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with CHECKPOINT_PATH.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def discard_recent_invalid_cache(seconds: float = 900.0) -> int:
    """Supprime les fichiers de cache récemment écrits et illisibles (écriture interrompue)."""
    cache = index_cache_dir()
    if not cache.is_dir():
        return 0
    cutoff = time.time() - seconds
    removed = 0
    for path in cache.glob("*.json"):
        try:
            if path.stat().st_mtime < cutoff:
                continue
            json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            try:
                path.unlink()
            except OSError:
                pass
            else:
                removed += 1
    return removed


def _excluded(pair: dict[str, Any], raison: str) -> dict[str, Any]:
    return {
        "pair_id": pair["pair_id"],
        "repo": pair["repo"],
        "base_commit": pair.get("base_commit"),
        "n_py_files": pair.get("n_py_files"),
        "statut": "exclue",
        "raison": raison,
        "date": now_iso(),
    }


def run(
    *,
    min_free_gb: float = MIN_FREE_GB,
    max_py_files: int = MAX_PY_FILES,
    retry_excluded: bool = False,
    use_cache: bool = True,
) -> None:
    pairs = [
        json.loads(line) for line in PAIRS_PATH.read_text(encoding="utf-8").splitlines() if line
    ]
    digest = sha256_file(PAIRS_PATH)
    if digest != PAIRS_SHA256:
        raise SystemExit(f"SHA-256 inattendu pour {PAIRS_PATH} : {digest}")
    done = read_checkpoint()
    if retry_excluded:
        done = {k: v for k, v in done.items() if v.get("statut") != "exclue"}

    pending = [pair for pair in pairs if pair["pair_id"] not in done]
    print(
        f"{len(pairs)} paires, {len(done)} déjà au checkpoint, {len(pending)} à mesurer "
        f"dans {len({p['repo'] for p in pending})} dépôts",
        flush=True,
    )
    low = set_low_priority()
    print(f"priorité basse : {'oui' if low else 'non disponible'}", flush=True)
    _rm_tree(CLONES_DIR)

    started = time.perf_counter()
    for number, pair in enumerate(pending, start=1):
        free_gb = shutil.disk_usage(DATA_DIR).free / (1024**3)
        if free_gb < min_free_gb:
            print(f"arrêt : {free_gb:.1f} Go libres < seuil {min_free_gb:.1f} Go", flush=True)
            break
        repo = pair["repo"]
        commit = pair["base_commit"]
        clone = CLONES_DIR / f"pair_{number:04d}"
        try:
            clone_at(repo, commit, clone)
            size = _tree_size_gb(clone)
            if size > MAX_CLONE_GB:
                append_checkpoint(
                    _excluded(pair, f"exclue (clone {size:.1f} Go > {MAX_CLONE_GB:.1f} Go)")
                )
                print(
                    f"[{number}/{len(pending)}] {pair['pair_id']} : clone {size:.1f} Go", flush=True
                )
                continue
            count = py_file_count(clone, commit)
            if count > max_py_files:
                append_checkpoint(_excluded(pair, f"exclue (taille : {count} fichiers .py)"))
                print(
                    f"[{number}/{len(pending)}] {pair['pair_id']} : {count} fichiers .py, exclue",
                    flush=True,
                )
                continue
            p0 = time.perf_counter()
            sparse_checkout(clone, commit)
            cache_disabled = False
            try:
                variants = measure_pair(clone, pair, use_cache=use_cache)
            except (UnicodeError, ValueError):
                # Un fichier source peut contenir un surrogate isolé : l'écriture du cache échoue.
                discard_recent_invalid_cache()
                variants = measure_pair(clone, pair, use_cache=False)
                cache_disabled = True
            seconds = round(time.perf_counter() - p0, 2)
            record = {
                "pair_id": pair["pair_id"],
                "repo": repo,
                "base_commit": commit,
                "n_py_files": pair.get("n_py_files"),
                "n_files_total": pair.get("n_files_total"),
                "secondes": seconds,
                "py_files_commit": count,
                "v1": variants["v1"],
                "v4": variants["v4"],
                "cache_desactive": cache_disabled,
                "date": now_iso(),
            }
            append_checkpoint(record)
            print(
                f"[{number}/{len(pending)}] {pair['pair_id']} : "
                f"v1={variants['v1']['best_rank']} v4={variants['v4']['best_rank']} "
                f"({seconds} s, {time.perf_counter() - started:.0f} s cumulés)",
                flush=True,
            )
        except (
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
            OSError,
            UnicodeError,
            ValueError,
        ) as exc:
            stderr = getattr(exc, "stderr", "") or str(exc)
            reason = (
                "erreur d'encodage du cache (surrogate isolé)"
                if isinstance(exc, UnicodeError)
                else _reason_from_error(stderr)
            )
            append_checkpoint(_excluded(pair, reason))
            print(f"[{number}/{len(pending)}] {pair['pair_id']} : {reason}", flush=True)
        finally:
            _rm_tree(clone)

    _rm_tree(CLONES_DIR)
    write_report()
    print(f"rapport écrit : {JSON_PATH}", flush=True)


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q / 100.0
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap_ci(
    values: list[float], *, resamples: int = BOOTSTRAP, seed: int = SEED
) -> list[float] | None:
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    means = [sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples)]
    return [round(percentile(means, 2.5), 4), round(percentile(means, 97.5), 4)]


def paired_delta_ci(
    left: list[float], right: list[float], *, resamples: int = BOOTSTRAP, seed: int = SEED
) -> list[float] | None:
    if not left or len(left) != len(right):
        return None
    rng = random.Random(seed)
    n = len(left)
    deltas = []
    for _ in range(resamples):
        picks = [rng.randrange(n) for _ in range(n)]
        deltas.append(sum(left[i] - right[i] for i in picks) / n)
    return [round(percentile(deltas, 2.5), 4), round(percentile(deltas, 97.5), 4)]


def mcnemar_exact(b: int, c: int) -> float:
    """p bilatéral exact de McNemar (loi binomiale sous H0)."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / (2**n)
    return min(1.0, 2.0 * tail)


def _variant_summary(
    records: list[dict[str, Any]], name: str, *, resamples: int = BOOTSTRAP
) -> dict[str, Any]:
    rows = [r[name] for r in records]
    out: dict[str, Any] = {"n": len(rows)}
    for metric in ("acc1", "acc5", "rr"):
        values = [float(row[metric]) for row in rows]
        out[metric] = round(_mean(values), 4) if values else None
        out[f"{metric}_ic95"] = bootstrap_ci(values, resamples=resamples)
    out["rangs"] = {
        "acc1": sum(1 for row in rows if row["acc1"]),
        "acc5": sum(1 for row in rows if row["acc5"]),
    }
    misses = Counter(row["miss_reason"] for row in rows if row["miss_reason"])
    out["echecs_par_raison"] = dict(misses)
    return out


def _bucket_variant_summary(
    rows: list[dict[str, Any]], name: str, *, resamples: int = BOOTSTRAP
) -> dict[str, Any]:
    summary = _variant_summary(rows, name, resamples=resamples)
    return {m: summary[m] for m in ("acc1", "acc1_ic95", "acc5", "acc5_ic95", "rr", "rr_ic95")}


def _comparison(records: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for metric in ("acc1", "acc5"):
        b = sum(1 for r in records if r["v1"][metric] and not r["v4"][metric])
        c = sum(1 for r in records if r["v4"][metric] and not r["v1"][metric])
        out[metric] = {"v1_seul": b, "v4_seul": c, "p_mcnemar": round(mcnemar_exact(b, c), 6)}
    left = [float(r["v1"]["rr"]) for r in records]
    right = [float(r["v4"]["rr"]) for r in records]
    out["mrr"] = {
        "delta_v4_moins_v1": round(_mean(right) - _mean(left), 4),
        "ic95_apparie": paired_delta_ci(right, left),
    }
    return out


def _bucket(n: int | None, gold: int) -> str:
    value = n if isinstance(n, int) and n > 0 else gold
    if value <= 1:
        return "1"
    if value <= 5:
        return "2-5"
    return "≥ 6"


def write_report(*, resamples: int = BOOTSTRAP) -> dict[str, Any]:
    records = list(read_checkpoint().values())
    measured = [r for r in records if r.get("statut") != "exclue" and r.get("v1") and r.get("v4")]
    excluded = [r for r in records if r.get("statut") == "exclue"]
    measured.sort(key=lambda r: r["pair_id"])

    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in measured:
        buckets[_bucket(record.get("n_py_files"), len(record["v1"]["gold"]))].append(record)

    report: dict[str, Any] = {
        "date": now_iso(),
        "methode": (
            "BM25 seul, niveau fichier ; requête = titre + corps de l'issue ; "
            "cible = fichiers .py hors tests de la PR ; checkout partiel des .py ; "
            "v1 = tests dans le corpus, v4 = tests exclus du corpus"
        ),
        "paires": {
            "fichier": "eval/sets/mined_pairs.jsonl",
            "sha256": PAIRS_SHA256,
            "total": 400,
            "au_checkpoint": len(records),
            "mesurees": len(measured),
            "exclues": len(excluded),
            "reste": 400 - len(records),
        },
        "variantes": {
            name: _variant_summary(measured, name, resamples=resamples) for name in ("v1", "v4")
        },
        "comparaison": _comparison(measured),
        "ventilation_n_fichiers": {
            key: {
                "n": len(rows),
                "v1": _bucket_variant_summary(rows, "v1", resamples=resamples),
                "v4": _bucket_variant_summary(rows, "v4", resamples=resamples),
            }
            for key, rows in sorted(buckets.items())
        },
        "durees": {
            "total_mesure_s": round(sum(float(r.get("secondes") or 0) for r in measured), 1),
            "mediane_pair_s": round(
                percentile([float(r.get("secondes") or 0) for r in measured], 50), 1
            )
            if measured
            else None,
        },
        "exclusions": excluded,
        "taches": measured,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    MARKDOWN_PATH.write_text(_markdown(report), encoding="utf-8", newline="\n")
    return report


def _fmt(value: Any) -> str:
    return "non mesuré" if value is None else f"{value:.4f}"


def _ci(value: list[float] | None) -> str:
    return "non mesuré" if value is None else f"[{value[0]:.4f} ; {value[1]:.4f}]"


def _fmt_ci(value: Any, ci: list[float] | None) -> str:
    return f"{_fmt(value)} {_ci(ci)}"


def _markdown(report: dict[str, Any]) -> str:
    paires = report["paires"]
    lines = [
        "# Localisation BM25 v1/v4 sur les 400 paires minées",
        "",
        f"Date : {report['date']}. Source des paires : `eval/sets/mined_pairs.jsonl` "
        f"(SHA-256 `{paires['sha256']}`).",
        "",
        "Requête = titre + corps de l'issue ; cible = fichiers `.py` hors tests de la PR ; "
        "clones légers supprimés après usage. v1 laisse les tests dans le corpus BM25, "
        "v4 les exclut.",
        "",
        f"Paires au checkpoint : {paires['au_checkpoint']} / {paires['total']} — "
        f"mesurées : **{paires['mesurees']}**, exclues : {paires['exclues']}, "
        f"restantes : {paires['reste']}.",
        "",
        "## Agrégat",
        "",
        "| Variante | n | Acc@1 | IC 95 % | Acc@5 | IC 95 % | MRR | IC 95 % |",
        "|---|---:|---:|---|---:|---|---:|---|",
    ]
    for name, label in (("v1", "v1 — tests dans le corpus"), ("v4", "v4 — tests exclus")):
        variant = report["variantes"][name]
        lines.append(
            f"| {label} | {variant['n']} | {_fmt(variant['acc1'])} | {_ci(variant['acc1_ic95'])} "
            f"| {_fmt(variant['acc5'])} | {_ci(variant['acc5_ic95'])} "
            f"| {_fmt(variant['rr'])} | {_ci(variant['rr_ic95'])} |"
        )
    comparison = report["comparaison"]
    lines += [
        "",
        "## Comparaison v1 / v4 (paires appariées)",
        "",
        "| Métrique | v1 seul | v4 seul | Test |",
        "|---|---:|---:|---|",
        f"| Acc@1 | {comparison['acc1']['v1_seul']} | {comparison['acc1']['v4_seul']} "
        f"| McNemar exact, p = {comparison['acc1']['p_mcnemar']:.4f} |",
        f"| Acc@5 | {comparison['acc5']['v1_seul']} | {comparison['acc5']['v4_seul']} "
        f"| McNemar exact, p = {comparison['acc5']['p_mcnemar']:.4f} |",
        f"| MRR | n/d | n/d | Δ (v4 - v1) = {comparison['mrr']['delta_v4_moins_v1']:+.4f}, "
        f"IC 95 % apparié {_ci(comparison['mrr']['ic95_apparie'])} |",
        "",
        "## Ventilation par nombre de fichiers `.py` de la PR",
        "",
        "| Fichiers | n | v1 Acc@1 [IC 95 %] | v1 Acc@5 [IC 95 %] | v1 MRR [IC 95 %] "
        "| v4 Acc@1 [IC 95 %] | v4 Acc@5 [IC 95 %] | v4 MRR [IC 95 %] |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, rows in report["ventilation_n_fichiers"].items():
        cells = [key, str(rows["n"])]
        for name in ("v1", "v4"):
            cells.extend(
                _fmt_ci(rows[name][m], rows[name][f"{m}_ic95"])
                for m in ("acc1", "acc5", "rr")
            )
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Temps et exclusions",
        "",
        f"Durée cumulée des paires mesurées : {report['durees']['total_mesure_s']} s ; "
        f"médiane {report['durees']['mediane_pair_s']} s par paire (indexation v1 + v4 comprise).",
        "",
    ]
    if report["exclusions"]:
        lines += ["| Paire | Dépôt | Raison |", "|---|---|---|"]
        for item in report["exclusions"]:
            lines.append(f"| `{item['pair_id']}` | {item['repo']} | {item['raison']} |")
    else:
        lines.append("Aucune paire exclue.")
    lines += [
        "",
        "## Limites",
        "",
        "- Localisation au niveau **fichier** seulement ; un fichier correct mais un symbole faux "
        "compte comme réussi.",
        "- BM25 lexical : une issue qui ne reprend pas les identifiants du code peut échouer sans "
        "que le dépôt soit en cause.",
        "- Les paires sont récentes (392 issues sur 400 datent de novembre 2026) : biais temporel "
        "connu, aucune inférence sur l'évolution des dépôts.",
        "- La paire dont le dépôt est introuvable est exclue, jamais comptée comme échec.",
        "",
    ]
    return "\n".join(lines)


def check() -> int:
    pairs = [
        json.loads(line) for line in PAIRS_PATH.read_text(encoding="utf-8").splitlines() if line
    ]
    digest = sha256_file(PAIRS_PATH)
    problems = []
    if digest != PAIRS_SHA256:
        problems.append(f"SHA-256 {digest} != {PAIRS_SHA256}")
    if len(pairs) != 400:
        problems.append(f"{len(pairs)} paires au lieu de 400")
    if len({p["pair_id"] for p in pairs}) != len(pairs):
        problems.append("pair_id dupliqué")
    per_repo = Counter(p["repo"] for p in pairs)
    if per_repo and max(per_repo.values()) > 5:
        problems.append(f"plus de 5 paires pour {per_repo.most_common(1)[0][0]}")
    for pair in pairs:
        if not gold_files(pair):
            problems.append(f"{pair['pair_id']} : aucune cible .py hors tests")
            break
    if problems:
        print("ECHEC : " + " ; ".join(problems))
        return 1
    print(
        f"OK : 400 paires, {len(per_repo)} dépôts, hash {digest}, "
        f"cibles .py hors tests présentes pour toutes."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="régénérer le rapport seul")
    parser.add_argument("--check", action="store_true", help="contrôle hors ligne puis sortie")
    parser.add_argument(
        "--retry-excluded", action="store_true", help="réessayer les paires exclues"
    )
    parser.add_argument(
        "--no-cache", action="store_true", help="ne pas lire ni écrire le cache d'index"
    )
    parser.add_argument("--min-free-gb", type=float, default=MIN_FREE_GB)
    parser.add_argument("--max-py-files", type=int, default=MAX_PY_FILES)
    parser.add_argument("--bootstrap", type=int, default=BOOTSTRAP)
    args = parser.parse_args(argv)

    if args.check:
        return check()
    if not args.report:
        run(
            min_free_gb=args.min_free_gb,
            max_py_files=args.max_py_files,
            retry_excluded=args.retry_excluded,
            use_cache=not args.no_cache,
        )
        return 0
    report = write_report(resamples=args.bootstrap)
    print(json.dumps(report["variantes"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
