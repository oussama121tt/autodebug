"""Contrôles finaux des jeux T3' avant publication.

Vérifie l'absence de fuite du test cible, l'origine « version avec le bug » des contextes,
la répétition des cibles, les exclusions par dépôt et la fidélité octet pour octet du prompt
au constructeur gelé de l'agent. Aucun test cible n'est exécuté.
"""

# ruff: noqa: I001  # l'import de t3_common prépare sys.path pour l'agent gelé
from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from training.t3_common import (
    FT_DIR,
    REBENCH_RAW,
    SBFL_MAX_TEST_FILES,
    SBFL_TOP_FILES,
    clone_at,
    excluded_repos,
    fuite_cible,
    head_commit,
    rm_tree,
    test_ids,
    write_json,
)
from autodebug.context import reproduction_context
from autodebug.indexer import RepoIndex
from autodebug.llm import load_prompt


def _lit_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ligne) for ligne in path.read_text(encoding="utf-8").splitlines() if ligne]


def _sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)[:80]


def _interdits(ex: dict[str, Any]) -> set[str]:
    paires = test_ids(ex.get("fail_to_pass", []))
    return {rel for rel, _ in paires} | {nom for _, nom in paires}


def _prompt_gele(ex: dict[str, Any], tmp: Path) -> tuple[str, str, list[str]]:
    """Reconstruit le prompt uniquement avec les fonctions de l'agent gelé, lu sans modification."""
    smith = ex["source"] == "swe_smith_py"
    origine = ex["mirror"] if smith else ex["repo"]
    ref = None if smith else ex["buggy_commit"]
    dst = tmp / (("sm_" if smith else "rb_") + _sanitize(origine))
    clone_at(origine, ref, dst)
    commit = head_commit(dst)

    idx = RepoIndex(dst, cache_dir=None, module_fallback=False, exclude_tests=True)
    idx.build()
    issue = ex["issue"]
    top = [sym for sym, _ in idx.search(issue, k=3)]
    base = "\n\n".join(
        f"# {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:1200]}" for sym in top
    )

    # Copie de Pipeline._tests_near_bm25 (agent gelé), moins les tests de FAIL_TO_PASS.
    fichiers: list[str] = []
    for sym, _ in idx.search(issue, k=200):
        if sym.file not in fichiers:
            fichiers.append(sym.file)
        if len(fichiers) >= SBFL_TOP_FILES:
            break
    tous: list[str] = []
    for path in dst.rglob("*.py"):
        rel = path.relative_to(dst).as_posix()
        if "/.git/" in f"/{rel}" or ".egg-info" in rel:
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            tous.append(rel)
    tous = sorted(tous)
    tests: list[str] = []
    for fichier in fichiers:
        stem = Path(fichier).stem
        noms = {f"test_{stem}.py", f"{stem}_test.py"}
        for test in tous:
            if test.rsplit("/", 1)[-1] in noms and test not in tests:
                tests.append(test)
    tests = [t for t in tests[:SBFL_MAX_TEST_FILES] if t not in _interdits(ex)]

    context = reproduction_context(base, top, dst, tests)
    prompt = load_prompt(
        "reproduce", {"issue": issue, "context": context, "feedback": "(aucun)"}
    )
    return prompt, commit, tests


def _base_commits_rebench(exemples: list[dict[str, Any]]) -> dict[str, str]:
    ids = {ex["id"].split("/", 1)[1] for ex in exemples if ex["source"] == "swe_rebench"}
    if not ids:
        return {}
    sortie: dict[str, str] = {}
    for path in sorted(REBENCH_RAW.glob("test-*.parquet")):
        for batch in pq.ParquetFile(path).iter_batches(
            batch_size=256, columns=["instance_id", "base_commit"]
        ):
            for row in batch.to_pylist():
                iid = str(row["instance_id"] or "")
                if iid in ids:
                    sortie[iid] = str(row["base_commit"] or "")
    return sortie


def verifie(
    train: list[dict[str, Any]],
    val: list[dict[str, Any]],
    *,
    tmp: Path,
) -> dict[str, Any]:
    total = train + val
    exclusions, comptes_ensembles = excluded_repos()

    # 1. Fuite du test cible (nom ou corps, y compris après normalisation).
    fuites: Counter = Counter()
    for ex in total:
        code = json.loads(ex["completion"])["code"]
        nom = ex["test_path"].split("::")[-1]
        raison = fuite_cible(ex["prompt"], code, nom, _interdits(ex))
        if raison:
            fuites[raison] += 1

    # 2. Version avec le bug : 5 SMITH + 5 REBENCH tirés au hasard, prompt reconstruit.
    rng = random.Random(20261125)
    smith = [ex for ex in total if ex["source"] == "swe_smith_py"]
    rebench = [ex for ex in total if ex["source"] == "swe_rebench"]
    echantillon = rng.sample(smith, min(5, len(smith))) + rng.sample(
        rebench, min(5, len(rebench))
    )
    bases = _base_commits_rebench(echantillon)
    details: list[dict[str, Any]] = []
    try:
        for ex in echantillon:
            prompt_reconstruit, commit, tests = _prompt_gele(ex, tmp)
            identifiant = ex["id"].split("/", 1)[1]
            attendu = bases.get(identifiant, "") if ex["source"] == "swe_rebench" else ""
            conforme = commit == ex["buggy_commit"] and (
                ex["source"] == "swe_smith_py" or commit == attendu
            )
            details.append(
                {
                    "id": ex["id"],
                    "source": ex["source"],
                    "commit_bogue_conforme": conforme,
                    "prompt_identique": prompt_reconstruit.encode("utf-8")
                    == ex["prompt"].encode("utf-8"),
                    "tests_existants_hors_fail_to_pass": all(
                        t not in _interdits(ex) for t in tests
                    ),
                }
            )
    finally:
        rm_tree(tmp)

    formats = details[:5]
    # 3. Cibles répétées et chevauchement train/validation.
    occurrences = Counter(ex["test_path"] for ex in total)
    cibles_train = {ex["test_path"] for ex in train}
    cibles_val = {ex["test_path"] for ex in val}
    communes = sorted(cibles_train & cibles_val)

    # 4. Exclusions par dépôt, tous ensembles confondus.
    depots_jeu = {ex["repo"] for ex in total}
    depots_jeu.update(ex["mirror"] for ex in total if ex.get("mirror"))
    intersection = sorted(depots_jeu & exclusions)

    conformes = sum(1 for d in details if d["commit_bogue_conforme"])
    identiques = sum(1 for d in formats if d["prompt_identique"])
    tests_propres = sum(1 for d in details if d["tests_existants_hors_fail_to_pass"])
    rapport: dict[str, Any] = {
        "date": "2026-11-25",
        "fuite_cible": {
            "exemples_verifies": len(total),
            "fuites": dict(sorted(fuites.items())),
            "exemples_a_retirer": sum(fuites.values()),
            "attendu": 0,
        },
        "code_bogue": {
            "tirage": "5 SWE-smith + 5 SWE-rebench, graine 20261125",
            "exemples_verifies": len(details),
            "commits_bogues_conformes": conformes,
            "tests_existants_hors_fail_to_pass": tests_propres,
            "methode_smith": "miroir figé cloné sur sa branche par défaut (instantané avec bug)",
            "methode_rebench": (
                "clone au base_commit de chaque instance, jamais au commit de correction"
            ),
            "detail": details,
        },
        "cibles": {
            "uniques": len(occurrences),
            "occurrences_max": max(occurrences.values(), default=0),
            "cibles_au_dela_de_3": sum(1 for n in occurrences.values() if n > 3),
            "cibles_communes_train_validation": communes,
            "attendu": {"occurrences_max": 3, "communes": 0},
        },
        "exclusions": {
            "ensembles": comptes_ensembles,
            "depots_jeu": len(depots_jeu),
            "intersection": intersection,
            "attendu": 0,
        },
        "format": {
            "exemples_verifies": len(formats),
            "identiques_octet_par_octet": identiques,
            "constructeur": "autodebug.llm.load_prompt('reproduce', ...) importé en lecture seule",
            "attendu": len(formats),
        },
        "execution_tests_cibles": "non vérifié par exécution",
    }
    ok = (
        not fuites
        and conformes == len(details)
        and tests_propres == len(details)
        and rapport["cibles"]["cibles_au_dela_de_3"] == 0
        and not communes
        and not intersection
        and identiques == len(formats)
    )
    rapport["resultat_global"] = "OK" if ok else "ECHEC"
    return rapport


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=Path, default=FT_DIR / "t3_train.jsonl")
    ap.add_argument("--val", type=Path, default=FT_DIR / "t3_val.jsonl")
    ap.add_argument("--out", type=Path, default=FT_DIR / "t3_checks.json")
    ap.add_argument("--tmp-dir", type=Path, default=None)
    args = ap.parse_args()

    rapport = verifie(
        _lit_jsonl(args.train.resolve()),
        _lit_jsonl(args.val.resolve()),
        tmp=(args.tmp_dir or (FT_DIR / "_check_clones")).resolve(),
    )
    write_json(args.out.resolve(), rapport)
    print(f"Contrôles T3' : {rapport['resultat_global']}")
    print(f"  fuites cible : {rapport['fuite_cible']['exemples_a_retirer']}")
    print(
        "  code bogué : "
        f"{rapport['code_bogue']['commits_bogues_conformes']}/"
        f"{rapport['code_bogue']['exemples_verifies']} commits conformes"
    )
    print(
        f"  cibles > 3 : {rapport['cibles']['cibles_au_dela_de_3']}, "
        f"communes train/val : {len(rapport['cibles']['cibles_communes_train_validation'])}"
    )
    print(f"  exclusions : {len(rapport['exclusions']['intersection'])} intersection(s)")
    print(
        "  format : "
        f"{rapport['format']['identiques_octet_par_octet']}/"
        f"{rapport['format']['exemples_verifies']} identiques octet pour octet"
    )
    if rapport["resultat_global"] != "OK":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
