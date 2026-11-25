"""FT2 — construction des exemples T3' (reproduction pytest).

Sources : SWE-smith-py (MIT, miroirs swesmith) et SWE-rebench split test (CC BY 4.0).
L'entrée reproduit exactement le prompt du nœud reproduce de l'agent gelé ; la sortie est le JSON
attendu par ce nœud. Aucun patch ni résultat de `final` n'est ouvert.
"""

from __future__ import annotations

import argparse
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from tokenizers import Tokenizer
from training.t3_common import (
    CUTOFF,
    FT_DIR,
    MAX_PER_REPO,
    REBENCH_RAW,
    SMITH_RAW,
    TOKENIZER_DIR,
    build_prompt,
    clone_at,
    completion,
    excluded_repos,
    extract_test,
    make_index,
    patched_file,
    rm_tree,
    sha256,
    smith_upstream_repo,
    test_ids,
    write_json,
    write_jsonl,
)


def _safe_stem(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", name.removeprefix("test_"))[:40] or "repro"


def _stats(values: list[int]) -> dict[str, float]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)

    def pct(q: float) -> float:
        if len(ordered) == 1:
            return float(ordered[0])
        pos = q * (len(ordered) - 1)
        lo = int(pos)
        hi = min(lo + 1, len(ordered) - 1)
        return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)

    return {
        "n": len(values),
        "moyenne": round(statistics.fmean(values), 2),
        "median": round(pct(0.5), 2),
        "p95": round(pct(0.95), 2),
        "min": ordered[0],
        "max": ordered[-1],
    }


def _tokenizer() -> Tokenizer:
    return Tokenizer.from_file(str(TOKENIZER_DIR / "tokenizer.json"))


def _example(
    *,
    ident: str,
    source: str,
    repo: str,
    prompt: str,
    code: str,
    test_path: str,
    tok: Tokenizer,
    extra: dict[str, str],
) -> dict[str, Any] | None:
    n_prompt = len(tok.encode(prompt).ids)
    sortie = completion(f"tests/test_repro_{_safe_stem(test_path.split('::')[-1])}.py", code)
    n_sortie = len(tok.encode(sortie).ids)
    if n_prompt >= 6000:
        return None
    return {
        "id": ident,
        "source": source,
        "repo": repo,
        "prompt": prompt,
        "completion": sortie,
        "test_path": test_path,
        "n_prompt_tokens": n_prompt,
        "n_completion_tokens": n_sortie,
        **extra,
    }


def smith_candidates(excluded: set[str]) -> dict[str, list[dict[str, Any]]]:
    """Instances regroupées par miroir, dépôt amont exclu, issue >= 20 mots."""
    groupes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    cols = ["instance_id", "repo", "problem_statement", "FAIL_TO_PASS"]
    for path in sorted(SMITH_RAW.glob("train-*.parquet")):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=256, columns=cols):
            for row in batch.to_pylist():
                upstream = smith_upstream_repo(row)
                mirror = str(row["repo"] or "")
                issue = str(row["problem_statement"] or "").strip()
                if not upstream or upstream in excluded or mirror in excluded:
                    continue
                if len(issue.split()) < 20 or not row["FAIL_TO_PASS"]:
                    continue
                if len(groupes[mirror]) >= 120:  # borne mémoire : 40 acceptés suffisent
                    continue
                groupes[mirror].append(
                    {
                        "id": f"smith/{row['instance_id']}",
                        "instance_id": str(row["instance_id"]),
                        "repo": upstream,
                        "issue": issue,
                        "tests": test_ids(row["FAIL_TO_PASS"]),
                        "mirror": mirror,
                    }
                )
    for mirror in groupes:
        groupes[mirror].sort(key=lambda r: r["id"])
    return dict(groupes)


def rebench_candidates(excluded: set[str], ids: set[str]) -> dict[str, list[dict[str, Any]]]:
    """Tâches réelles du split test, créées avant le cutoff, regroupées par dépôt."""
    groupes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    cols = [
        "instance_id",
        "repo",
        "created_at",
        "base_commit",
        "problem_statement",
        "test_patch",
        "FAIL_TO_PASS",
    ]
    for path in sorted(REBENCH_RAW.glob("test-*.parquet")):
        parquet = pq.ParquetFile(path)
        for batch in parquet.iter_batches(batch_size=128, columns=cols):
            for row in batch.to_pylist():
                iid = str(row["instance_id"] or "")
                repo = str(row["repo"] or "")
                if iid not in ids or repo in excluded:
                    continue
                if str(row["created_at"] or "") >= CUTOFF:
                    continue
                issue = str(row["problem_statement"] or "").strip()
                if len(issue.split()) < 20 or not row["FAIL_TO_PASS"]:
                    continue
                if len(groupes[repo]) >= 60:  # borne mémoire : 40 acceptés suffisent
                    continue
                groupes[repo].append(
                    {
                        "id": f"rebench/{iid}",
                        "instance_id": iid,
                        "repo": repo,
                        "commit": str(row["base_commit"] or ""),
                        "created_at": str(row["created_at"] or ""),
                        "issue": issue,
                        "test_patch": str(row["test_patch"] or ""),
                        "tests": test_ids(row["FAIL_TO_PASS"]),
                    }
                )
    for repo in groupes:
        groupes[repo].sort(key=lambda r: r["id"])
    return dict(groupes)


def build_smith(
    groupes: dict[str, list[dict[str, Any]]],
    *,
    target: int,
    tok: Tokenizer,
    tmp: Path,
    rejects: Counter,
) -> list[dict[str, Any]]:
    exemples: list[dict[str, Any]] = []
    par_depot: Counter = Counter()
    vus: set[str] = set()
    traites = 0
    for mirror in sorted(groupes, key=lambda m: (-len(groupes[m]), m)):
        if len(exemples) >= target:
            break
        traites += 1
        if traites % 10 == 0:
            print(f"FT2 smith : {traites} miroirs, {len(exemples)}/{target} exemples", flush=True)
        nom_miroir = mirror.split("/", 1)[-1]
        dst = tmp / ("sm_" + re.sub(r"[^A-Za-z0-9_]", "_", nom_miroir)[:80])
        try:
            # Miroir SWE-smith = instantané sans historique : toujours la branche par défaut.
            clone_at(mirror, None, dst)
        except Exception as exc:
            rejects[f"clone:{type(exc).__name__}"] += 1
            continue
        try:
            index = make_index(dst)
            for row in groupes[mirror]:
                if len(exemples) >= target:
                    break
                if par_depot[row["repo"]] >= MAX_PER_REPO or par_depot[mirror] >= MAX_PER_REPO:
                    rejects["depot_plein"] += 1
                    continue
                code = None
                cible = ""
                for rel, name in row["tests"]:
                    fichier = dst / rel
                    if not fichier.is_file():
                        continue
                    code = extract_test(
                        fichier.read_text(encoding="utf-8", errors="replace"),
                        name,
                        rejects=rejects,
                    )
                    if code:
                        cible = f"{rel}::{name}"
                        break
                if not code:
                    rejects["test_inextractible"] += 1
                    continue
                prompt, _tests = build_prompt(row["issue"], dst, index=index)
                ex = _example(
                    ident=row["id"],
                    source="swe_smith_py",
                    repo=row["repo"],
                    prompt=prompt,
                    code=code,
                    test_path=cible,
                    tok=tok,
                    extra={"mirror": mirror},
                )
                if ex is None:
                    rejects["prompt_trop_long"] += 1
                    continue
                cle = sha256_str(ex["prompt"] + "\n" + ex["completion"])
                if cle in vus:
                    rejects["doublon"] += 1
                    continue
                vus.add(cle)
                exemples.append(ex)
                par_depot[row["repo"]] += 1
                par_depot[mirror] += 1
        finally:
            rm_tree(dst)
    return exemples


def build_rebench(
    groupes: dict[str, list[dict[str, Any]]],
    *,
    target: int,
    tok: Tokenizer,
    tmp: Path,
    rejects: Counter,
) -> list[dict[str, Any]]:
    exemples: list[dict[str, Any]] = []
    par_depot: Counter = Counter()
    vus: set[str] = set()
    traites = 0
    for repo in sorted(groupes, key=lambda r: (-len(groupes[r]), r)):
        if len(exemples) >= target:
            break
        if par_depot[repo] >= MAX_PER_REPO:
            continue
        traites += 1
        if traites % 25 == 0:
            print(f"FT2 rebench : {traites} dépôts, {len(exemples)}/{target} exemples", flush=True)
        dst = tmp / ("rb_" + re.sub(r"[^A-Za-z0-9_]", "_", repo)[:80])
        try:
            clone_at(repo, groupes[repo][0]["commit"], dst)
        except Exception as exc:
            rejects[f"clone:{type(exc).__name__}"] += 1
            continue
        try:
            index = make_index(dst)
            for row in groupes[repo]:
                if len(exemples) >= target or par_depot[repo] >= MAX_PER_REPO:
                    break
                code = None
                cible = ""
                for rel, name in row["tests"]:
                    fichier = dst / rel
                    original = (
                        fichier.read_text(encoding="utf-8", errors="replace")
                        if fichier.is_file()
                        else ""
                    )
                    patché = patched_file(original, row["test_patch"], rel)
                    if patché is None:
                        continue
                    code = extract_test(patché, name, rejects=rejects)
                    if code:
                        cible = f"{rel}::{name}"
                        break
                if not code:
                    rejects["test_inextractible"] += 1
                    continue
                prompt, _tests = build_prompt(row["issue"], dst, index=index)
                ex = _example(
                    ident=row["id"],
                    source="swe_rebench",
                    repo=repo,
                    prompt=prompt,
                    code=code,
                    test_path=cible,
                    tok=tok,
                    extra={"created_at": row["created_at"], "commit": row["commit"]},
                )
                if ex is None:
                    rejects["prompt_trop_long"] += 1
                    continue
                cle = sha256_str(ex["prompt"] + "\n" + ex["completion"])
                if cle in vus:
                    rejects["doublon"] += 1
                    continue
                vus.add(cle)
                exemples.append(ex)
                par_depot[repo] += 1
        finally:
            rm_tree(dst)
    return exemples


def sha256_str(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_by_repo(
    exemples: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    import random

    repos = sorted({ex["repo"] for ex in exemples})
    rng = random.Random(42)
    rng.shuffle(repos)
    n_val = max(1, round(0.1 * len(repos))) if repos else 0
    val_repos = set(repos[:n_val])
    train = [ex for ex in exemples if ex["repo"] not in val_repos]
    val = [ex for ex in exemples if ex["repo"] in val_repos]
    return train, val


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-smith", type=int, default=2000)
    ap.add_argument("--target-rebench", type=int, default=1000)
    ap.add_argument("--out-dir", type=Path, default=FT_DIR)
    ap.add_argument("--tmp-dir", type=Path, default=None)
    args = ap.parse_args()

    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    tmp = (args.tmp_dir or (out / "_clones")).resolve()
    tmp.mkdir(parents=True, exist_ok=True)

    excluded, _set_counts = excluded_repos()
    tok = _tokenizer()
    rejects: Counter = Counter()

    meta = pq.read_table(
        Path("data/inventory_full/rebench_full_metadata.parquet"),
        columns=["instance_id", "repo", "created_at", "n_fail_to_pass"],
    ).to_pylist()
    ids = {
        str(r["instance_id"])
        for r in meta
        if str(r["created_at"]) < CUTOFF
        and r["repo"] not in excluded
        and (r["n_fail_to_pass"] or 0) > 0
    }

    smith = build_smith(
        smith_candidates(excluded),
        target=args.target_smith,
        tok=tok,
        tmp=tmp,
        rejects=rejects,
    )
    print(f"FT2 SWE-smith : {len(smith)} exemples")
    rebench = build_rebench(
        rebench_candidates(excluded, ids),
        target=args.target_rebench,
        tok=tok,
        tmp=tmp,
        rejects=rejects,
    )
    print(f"FT2 SWE-rebench : {len(rebench)} exemples")
    rm_tree(tmp)

    train, val = split_by_repo(smith + rebench)
    p_train, p_val = out / "t3_train.jsonl", out / "t3_val.jsonl"
    write_jsonl(p_train, train)
    write_jsonl(p_val, val)

    stats: dict[str, Any] = {
        "date": "2026-11-25",
        "graine_decoupage": 42,
        "regle_split": "90 % / 10 % des dépôts, aucun dépôt commun",
        "effectifs": {"total": len(train) + len(val), "train": len(train), "validation": len(val)},
        "par_source": {
            name: {
                "train": sum(1 for e in train if e["source"] == name),
                "validation": sum(1 for e in val if e["source"] == name),
            }
            for name in ("swe_smith_py", "swe_rebench")
        },
        "sha256": {p_train.name: sha256(p_train), p_val.name: sha256(p_val)},
        "tokens": {
            split: {
                "prompt": _stats([e["n_prompt_tokens"] for e in rows]),
                "completion": _stats([e["n_completion_tokens"] for e in rows]),
            }
            for split, rows in (("train", train), ("validation", val))
        },
        "depots": {
            split: dict(sorted(Counter(e["repo"] for e in rows).items()))
            for split, rows in (("train", train), ("validation", val))
        },
        "rejets": dict(sorted(rejects.items())),
    }
    write_json(out / "t3_stats.json", stats)
    print(f"Écrits : {p_train.name}, {p_val.name}, t3_stats.json")
    print("Rejets :", dict(rejects))


if __name__ == "__main__":
    main()
