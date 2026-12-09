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
    head_commit,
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


def _parallele_ordre(taches: list[Any], fonction: Any, *, workers: int = 4) -> Any:
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futurs = [pool.submit(fonction, t) for t in taches[:workers]]
        for tache in taches[workers:]:
            yield futurs.pop(0).result()
            futurs.append(pool.submit(fonction, tache))
        while futurs:
            yield futurs.pop(0).result()


def _smith_unite(
    tache: tuple[int, str],
    groupes: dict[str, list[dict[str, Any]]],
    tok: Tokenizer,
    tmp: Path,
) -> tuple[list[dict[str, Any]], Counter]:
    numero, mirror = tache
    locaux: list[dict[str, Any]] = []
    rejects: Counter = Counter()
    nom_miroir = mirror.split("/", 1)[-1]
    dst = tmp / (f"w{numero}_sm_" + re.sub(r"[^A-Za-z0-9_]", "_", nom_miroir)[:70])
    try:
        # Miroir SWE-smith = instantané sans historique : toujours la branche par défaut.
        clone_at(mirror, None, dst)
        buggy_commit = head_commit(dst)
    except Exception as exc:
        rejects[f"clone:{type(exc).__name__}"] += 1
        return locaux, rejects
    try:
        index = make_index(dst)
        for row in groupes[mirror]:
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
            interdits = {rel for rel, _ in row["tests"]} | {name for _, name in row["tests"]}
            prompt, tests, fuite = build_prompt(
                row["issue"],
                dst,
                index=index,
                interdits=interdits,
                cible=(cible.split("::", 1)[0], cible.split("::")[-1], code),
            )
            if fuite:
                rejects[f"fuite_cible:{fuite}"] += 1
                continue
            if any(t in interdits for t in tests):
                rejects["fuite_test_existant"] += 1
                continue
            ex = _example(
                ident=row["id"],
                source="swe_smith_py",
                repo=row["repo"],
                prompt=prompt,
                code=code,
                test_path=cible,
                tok=tok,
                extra={
                    "mirror": mirror,
                    "buggy_commit": buggy_commit,
                    "buggy_ref": "branche par défaut du miroir",
                    "issue": row["issue"],
                    "fail_to_pass": [f"{rel}::{name}" for rel, name in row["tests"]],
                    "tests_existants": tests,
                },
            )
            if ex is None:
                rejects["prompt_trop_long"] += 1
                continue
            locaux.append(ex)
    finally:
        rm_tree(dst)
    return locaux, rejects


def build_smith(
    groupes: dict[str, list[dict[str, Any]]],
    *,
    target: int,
    tok: Tokenizer,
    tmp: Path,
    rejects: Counter,
    cible_count: Counter,
) -> list[dict[str, Any]]:
    exemples: list[dict[str, Any]] = []
    par_depot: Counter = Counter()
    vus: set[str] = set()
    ordre = sorted(groupes, key=lambda m: (-len(groupes[m]), m))
    taches = list(enumerate(ordre))
    traites = 0
    for locaux, locaux_rejets in _parallele_ordre(
        taches, lambda t: _smith_unite(t, groupes, tok, tmp)
    ):
        traites += 1
        rejects.update(locaux_rejets)
        if traites % 10 == 0:
            print(f"FT2 smith : {traites} miroirs, {len(exemples)}/{target} exemples", flush=True)
        for ex in locaux:
            if len(exemples) >= target:
                return exemples
            if par_depot[ex["repo"]] >= MAX_PER_REPO or par_depot[ex["mirror"]] >= MAX_PER_REPO:
                rejects["depot_plein"] += 1
                continue
            if cible_count[ex["test_path"]] >= 3:
                rejects["cible_repetee"] += 1
                continue
            cle = sha256_str(ex["prompt"] + "\n" + ex["completion"])
            if cle in vus:
                rejects["doublon"] += 1
                continue
            vus.add(cle)
            cible_count[ex["test_path"]] += 1
            exemples.append(ex)
            par_depot[ex["repo"]] += 1
            par_depot[ex["mirror"]] += 1
    return exemples


def _rebench_unite(
    tache: tuple[int, str],
    groupes: dict[str, list[dict[str, Any]]],
    tok: Tokenizer,
    tmp: Path,
) -> tuple[list[dict[str, Any]], Counter]:
    numero, repo = tache
    locaux: list[dict[str, Any]] = []
    rejects: Counter = Counter()
    dst = tmp / (f"w{numero}_rb_" + re.sub(r"[^A-Za-z0-9_]", "_", repo)[:70])
    commit_courant = ""
    index: Any = None
    buggy_commit = ""
    try:
        for row in groupes[repo]:
            # Chaque instance a son propre base_commit : contexte reconstruit sur la version boguée
            # exacte de cette instance, jamais sur une autre ni sur le commit de correction.
            if row["commit"] != commit_courant:
                try:
                    clone_at(repo, row["commit"], dst)
                    buggy_commit = head_commit(dst)
                    index = make_index(dst)
                    commit_courant = row["commit"]
                except Exception as exc:
                    rejects[f"clone:{type(exc).__name__}"] += 1
                    continue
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
            interdits = {rel for rel, _ in row["tests"]} | {name for _, name in row["tests"]}
            prompt, tests, fuite = build_prompt(
                row["issue"],
                dst,
                index=index,
                interdits=interdits,
                cible=(cible.split("::", 1)[0], cible.split("::")[-1], code),
            )
            if fuite:
                rejects[f"fuite_cible:{fuite}"] += 1
                continue
            if any(t in interdits for t in tests):
                rejects["fuite_test_existant"] += 1
                continue
            ex = _example(
                ident=row["id"],
                source="swe_rebench",
                repo=repo,
                prompt=prompt,
                code=code,
                test_path=cible,
                tok=tok,
                extra={
                    "created_at": row["created_at"],
                    "commit": row["commit"],
                    "buggy_commit": buggy_commit,
                    "buggy_ref": "base_commit de la tâche",
                    "issue": row["issue"],
                    "fail_to_pass": [f"{rel}::{name}" for rel, name in row["tests"]],
                    "tests_existants": tests,
                },
            )
            if ex is None:
                rejects["prompt_trop_long"] += 1
                continue
            locaux.append(ex)
    finally:
        rm_tree(dst)
    return locaux, rejects


def build_rebench(
    groupes: dict[str, list[dict[str, Any]]],
    *,
    target: int,
    tok: Tokenizer,
    tmp: Path,
    rejects: Counter,
    cible_count: Counter,
) -> list[dict[str, Any]]:
    exemples: list[dict[str, Any]] = []
    par_depot: Counter = Counter()
    vus: set[str] = set()
    ordre = sorted(groupes, key=lambda r: (-len(groupes[r]), r))
    taches = list(enumerate(ordre))
    traites = 0
    for locaux, locaux_rejets in _parallele_ordre(
        taches, lambda t: _rebench_unite(t, groupes, tok, tmp)
    ):
        traites += 1
        rejects.update(locaux_rejets)
        if traites % 25 == 0:
            print(f"FT2 rebench : {traites} dépôts, {len(exemples)}/{target} exemples", flush=True)
        for ex in locaux:
            if len(exemples) >= target:
                return exemples
            if par_depot[ex["repo"]] >= MAX_PER_REPO:
                rejects["depot_plein"] += 1
                continue
            if cible_count[ex["test_path"]] >= 3:
                rejects["cible_repetee"] += 1
                continue
            cle = sha256_str(ex["prompt"] + "\n" + ex["completion"])
            if cle in vus:
                rejects["doublon"] += 1
                continue
            vus.add(cle)
            cible_count[ex["test_path"]] += 1
            exemples.append(ex)
            par_depot[ex["repo"]] += 1
    return exemples


def sha256_str(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_by_repo(
    exemples: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Découpage 90/10 par dépôt, en gardant chaque cible dans un seul split.

    Les dépôts qui partagent la même cible forment une composante indissociable : sinon une
    même fonction de test pourrait apparaître à la fois dans train et dans validation.
    """
    import random

    repos = sorted({ex["repo"] for ex in exemples})
    if not repos:
        return [], []
    parent = {r: r for r in repos}

    def trouve(r: str) -> str:
        while parent[r] != r:
            parent[r] = parent[parent[r]]
            r = parent[r]
        return r

    par_cible: dict[str, str] = {}
    for ex in exemples:
        cle = ex["test_path"]
        if cle in par_cible:
            a, b = trouve(par_cible[cle]), trouve(ex["repo"])
            if a != b:
                parent[b] = a
        else:
            par_cible[cle] = ex["repo"]
    composantes: dict[str, list[str]] = defaultdict(list)
    for repo in repos:
        composantes[trouve(repo)].append(repo)
    groupes = list(composantes.values())
    rng = random.Random(42)
    rng.shuffle(groupes)
    n_val = max(1, round(0.1 * len(repos)))
    val_repos: set[str] = set()
    for groupe in groupes:
        if len(val_repos) >= n_val:
            break
        val_repos.update(groupe)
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
    rm_tree(tmp)
    tmp.mkdir(parents=True, exist_ok=True)

    excluded, _set_counts = excluded_repos()
    tok = _tokenizer()
    rejects: Counter = Counter()
    cible_count: Counter = Counter()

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
        cible_count=cible_count,
    )
    print(f"FT2 SWE-smith : {len(smith)} exemples")
    rebench = build_rebench(
        rebench_candidates(excluded, ids),
        target=args.target_rebench,
        tok=tok,
        tmp=tmp,
        rejects=rejects,
        cible_count=cible_count,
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
        "cibles": {
            "uniques": len({ex["test_path"] for ex in train + val}),
            "max_occurrences": max(
                Counter(ex["test_path"] for ex in train + val).values(), default=0
            ),
        },
        "rejets": dict(sorted(rejects.items())),
    }
    write_json(out / "t3_stats.json", stats)
    print(f"Écrits : {p_train.name}, {p_val.name}, t3_stats.json")
    print("Rejets :", dict(rejects))


if __name__ == "__main__":
    main()
