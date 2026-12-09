"""Construit eval/sets/dev_easy_v2.txt : 40 tâches, mêmes critères que dev_easy, graine 42.

À lancer seulement si plus de 25 % de dev_easy est invalide (``eval.dev_easy_validity``).

Règles (chef de projet, 24/11/2026) :
- source : UNIQUEMENT le split ``filtered`` de SWE-rebench (parquet de data/raw lu par le harnais) ;
- mêmes critères que dev_easy (``eval.inventory_full`` : filtres d'inventaire, un seul fichier .py,
  un seul hunk, FAIL_TO_PASS non vide, au plus 3 par dépôt, graine 42) ;
- exclusions : les 6 ensembles figés (par identifiant et par URL de PR) ET dev_easy ;
- réutilisation : les tâches de dev_easy déjà valides et passées (checkpoint sans ``env_invalide``)
  restent dans v2, avec leur résultat (même identifiant = même résultat, pas de relance) ; les
  tâches invalides de dev_easy sont remplacées. Les nouvelles tâches complètent jusqu'à 40, tirées
  dans l'ordre de la graine 42, avec le plafond de 3 par dépôt compté sur l'ensemble (réutilisées
  comprises) ;
- dev_easy reste figé tel quel ; v2 est figé à son tour (SHA-256 écrit dans le rapport, refus de
  réécrire un fichier existant).

Usage : python -m eval.build_dev_easy_v2
Sorties : eval/sets/dev_easy_v2.txt, eval/results/dev_easy_v2_build.json
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = ROOT / "eval" / "sets"
RES = ROOT / "eval" / "results"
OUT_SET = SETS / "dev_easy_v2.txt"
SIZE = 40
SEED = 42
MAX_PER_REPO = 3


def repo_of(instance_id: str) -> str:
    return instance_id[: instance_id.rfind("-")].replace("__", "/")


def choose(
    pool: list,
    excluded_ids: set[str],
    excluded_urls: set[str],
    reused_ids: list[str],
    *,
    size: int = SIZE,
    max_per_repo: int = MAX_PER_REPO,
    seed: int = SEED,
) -> tuple[list[str], list[str]]:
    """(identifiants de v2 triés, nouvelles tâches). ``pool`` : tâches du split filtered."""
    per_repo: Counter = Counter(repo_of(i) for i in reused_ids)
    candidates = sorted(
        (
            t
            for t in pool
            if t.dev_easy_eligible
            and t.instance_id not in excluded_ids
            and t.pr_url not in excluded_urls
        ),
        key=lambda t: t.instance_id,
    )
    random.Random(seed).shuffle(candidates)
    new: list[str] = []
    for t in candidates:
        if len(reused_ids) + len(new) >= size:
            break
        if per_repo[t.repo] >= max_per_repo:
            continue
        new.append(t.instance_id)
        per_repo[t.repo] += 1
    if len(reused_ids) + len(new) != size:
        raise RuntimeError(f"v2 : {len(reused_ids) + len(new)} tâches trouvées, {size} requises")
    return sorted([*reused_ids, *new]), new


def valid_processed(recs: dict[str, dict]) -> list[str]:
    """Tâches de dev_easy passées dont l'environnement est valide (checkpoint sans env_invalide)."""
    return sorted(i for i, r in recs.items() if not r.get("env_invalide"))


def main() -> int:
    from eval.dev_easy_validity import filtered_ids, load_all
    from eval.inventory_full import dedupe, frozen_ids_and_urls, full_tasks
    from eval.swe_harness import PARQUET

    if OUT_SET.exists():
        print(f"REFUS : {OUT_SET.name} existe déjà (figé). Rien n'est réécrit.")
        return 2
    dev_easy = [x for x in (SETS / "dev_easy.txt").read_text(encoding="utf-8").split() if x]
    reused = [i for i in valid_processed(load_all()) if i in set(dev_easy)]
    tasks, _rejects, _raw = full_tasks([PARQUET])  # split filtered, mêmes filtres que l'inventaire
    pool = dedupe(tasks)
    frozen_ids, frozen_urls = frozen_ids_and_urls()
    ids, new = choose(pool, frozen_ids | set(dev_easy), frozen_urls, reused)
    in_filtered = filtered_ids()
    assert all(i in in_filtered for i in ids), "tâche hors du split filtered"
    data = ("\n".join(ids) + "\n").encode("utf-8")
    OUT_SET.write_bytes(data)
    report = {
        "fichier": "eval/sets/dev_easy_v2.txt",
        "sha256": hashlib.sha256(data).hexdigest(),
        "taches": len(ids),
        "reutilisees_de_dev_easy": reused,
        "nouvelles": new,
        "remplacees_de_dev_easy": sorted(set(dev_easy) - set(reused)),
        "depots_distincts": len({repo_of(i) for i in ids}),
        "max_par_depot": max(Counter(repo_of(i) for i in ids).values()),
        "source": "split filtered de SWE-rebench (data/raw)",
    }
    (RES / "dev_easy_v2_build.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
