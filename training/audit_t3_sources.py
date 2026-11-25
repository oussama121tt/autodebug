"""FT1 — audit des sources T3' : licences, exclusions par dépôt, éligibilité.

N'ouvre ni les patchs ni les résultats de `final` ; lit uniquement les listes d'identifiants
des ensembles figés (nécessaires à l'exclusion par dépôt).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pyarrow.parquet as pq
from tokenizers import Tokenizer
from training.t3_common import (
    CUTOFF,
    REBENCH_RAW,
    SMITH_RAW,
    TOKENIZER_DIR,
    excluded_repos,
    smith_upstream_repo,
    write_json,
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--all-smith", action="store_true", help="auditer les 11 shards au lieu du premier"
    )
    args = ap.parse_args()

    excluded, set_counts = excluded_repos()
    audit: dict[str, object] = {
        "date": "2026-11-25",
        "licences": {
            "SWE-bench/SWE-smith-py": "MIT (cardData.license = mit, API HF)",
            "nebius/SWE-rebench": "CC BY 4.0 (cardData.license = cc-by-4.0, API HF)",
            "Qwen/Qwen3.5-2B (tokenizer)": "Apache 2.0 (tags HF license:apache-2.0)",
        },
        "regle_cutoff": f"created_at < {CUTOFF} pour SWE-rebench",
        "exclusions": {"repos_uniques": len(excluded), "lignes_par_fichier": set_counts},
    }

    shards = sorted(SMITH_RAW.glob("train-*.parquet"))
    if not shards:
        raise SystemExit("Aucun parquet SWE-smith dans data/raw/ ; téléchargement FT1 requis.")
    if not args.all_smith:
        shards = shards[:1]
    smith_total = 0
    smith_upstream_excluded = 0
    smith_repos: set[str] = set()
    smith_repos_after: set[str] = set()
    smith_keep_issue = 0
    smith_fail = 0
    for path in shards:
        rows = pq.read_table(
            path, columns=["instance_id", "repo", "problem_statement", "FAIL_TO_PASS"]
        ).to_pylist()
        smith_total += len(rows)
        for row in rows:
            smith_repos.add(str(row["repo"]))
            upstream = smith_upstream_repo(row)
            if upstream and upstream in excluded:
                smith_upstream_excluded += 1
                continue
            smith_repos_after.add(str(row["repo"]))
            fail = row["FAIL_TO_PASS"] or []
            if fail:
                smith_fail += 1
            if len(str(row["problem_statement"] or "").split()) >= 20:
                smith_keep_issue += 1
    audit["swe_smith_py"] = {
        "shards_audites": len(shards),
        "lignes": smith_total,
        "miroirs_distincts": len(smith_repos),
        "exclus_par_depot_amont": smith_upstream_excluded,
        "miroirs_restants": len(smith_repos_after),
        "avec_fail_to_pass": smith_fail,
        "issue_20_mots_ou_plus": smith_keep_issue,
    }

    meta = pq.read_table(
        Path("data/inventory_full/rebench_full_metadata.parquet"),
        columns=["instance_id", "repo", "created_at", "n_fail_to_pass"],
    ).to_pylist()
    avant = [r for r in meta if str(r["created_at"]) < CUTOFF]
    gardes = [r for r in avant if r["repo"] not in excluded and (r["n_fail_to_pass"] or 0) > 0]
    audit["swe_rebench"] = {
        "pool_metadata": len(meta),
        "avant_cutoff": len(avant),
        "exclus_par_depot": len(avant) - len(gardes),
        "eligibles": len(gardes),
        "depots_eligibles": len({r["repo"] for r in gardes}),
    }
    test_files = sorted(REBENCH_RAW.glob("test-*.parquet"))
    audit["swe_rebench"]["parquets_split_test"] = [p.name for p in test_files]

    tok = Tokenizer.from_file(str(TOKENIZER_DIR / "tokenizer.json"))
    sample = tok.encode("def test_x():\n    assert 1 == 2\n")
    audit["tokenizer"] = {
        "modele": "Qwen/Qwen3.5-2B",
        "fichier": str(TOKENIZER_DIR / "tokenizer.json"),
        "tokens_exemple_assert": len(sample.ids),
        "longueur_max_prompt": 6000,
        "note": "le comptage réel est fait pendant FT2 avec ce même tokenizer, sur CPU",
    }

    out = Path("data/ft/source_audit.json")
    write_json(out, audit)
    print(f"Audit FT1 écrit dans {out}")
    for key in ("swe_smith_py", "swe_rebench", "exclusions"):
        print(key, audit[key])


if __name__ == "__main__":
    main()
