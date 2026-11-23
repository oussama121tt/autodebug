"""Inventaire complet de SWE-rebench (split ``test``, 21 336 tâches).

`eval/inventory.py` ne lit que le split ``filtered`` (6 542 tâches), un sous-ensemble curé
destiné au classement : c'est la cause de l'écart avec les 21 336 tâches annoncées. Ce module
lit le split ``test`` complet, aux mêmes révisions épinglées, et applique **les mêmes filtres**
que ``eval/inventory.py`` : URL de PR connue, patch qui touche un ``.py``, ``FAIL_TO_PASS`` non
vide, ``docker_image`` renseigné, dédoublonnage par URL de PR.

Métadonnées seulement : aucune image Docker n'est téléchargée ni lancée. Les parquets bruts
restent dans ``data/raw/`` (ignoré par Git) ; la sortie ne contient ni patch ni énoncé, mais des
compteurs de forme du patch (fichiers, hunks, lignes ajoutées/retirées).

Sorties dans ``data/inventory_full/`` :
- ``rebench_full_metadata.parquet`` : une ligne par tâche retenue ;
- ``rebench_full_report.json`` : effectifs, rejets, répartitions et SHA-256.

Option ``--write-dev-easy`` : tire ``eval/sets/dev_easy.txt`` (40 tâches, graine 42, au plus 3
par dépôt, aucune tâche des six ensembles figés par identifiant ni par URL de PR) à partir des
tâches dont le patch ne modifie qu'un seul fichier Python en un seul hunk.

Usage :
    python -m eval.inventory_full
    python -m eval.inventory_full --write-dev-easy
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eval.inventory import (
    COLS_BASE,
    REBENCH_REPO,
    REBENCH_REV,
    SETS_DIR,
    Task,
    check,
    download,
    instance_pr_number,
    load_rows,
    parse_day,
    pr_url,
    sha256_bytes,
    sha256_file,
    touches_python,
)

from autodebug.config import DATA_DIR

# Le split complet est le split ``test`` (deux fichiers) ; ``filtered`` est le sous-ensemble
# curé de 6 542 tâches utilisé par eval/inventory.py.
FULL_FILES = [
    "data/test-00000-of-00002.parquet",
    "data/test-00001-of-00002.parquet",
]
OUT_DIR = DATA_DIR / "inventory_full"
DEV_EASY_PATH = SETS_DIR / "dev_easy.txt"
FROZEN_SETS = (
    "tuning.txt",
    "compare.txt",
    "ablation.txt",
    "final.txt",
    "loc200.txt",
    "synth60.txt",
)
DEV_EASY_SIZE = 40
DEV_EASY_SEED = 42
DEV_EASY_MAX_PER_REPO = 3

RE_DIFF_FILE = re.compile(r"^diff --git a/(\S+)", re.MULTILINE)
RE_HUNK = re.compile(r"^@@ ", re.MULTILINE)
RE_ADDED = re.compile(r"^\+(?!\+\+ )", re.MULTILINE)
RE_REMOVED = re.compile(r"^-(?!-- )", re.MULTILINE)


@dataclass(frozen=True)
class FullTask:
    """Tâche éligible + forme du patch de référence (métadonnées seulement)."""

    instance_id: str
    repo: str
    pr_url: str
    created_at: str
    docker_image: str
    n_fail_to_pass: int
    patch_files: int
    patch_py_files: int
    patch_hunks: int
    patch_added_lines: int
    patch_removed_lines: int

    @property
    def single_py_file(self) -> bool:
        return self.patch_files == 1 and self.patch_py_files == 1

    @property
    def single_hunk(self) -> bool:
        return self.patch_hunks == 1

    @property
    def dev_easy_eligible(self) -> bool:
        return self.single_py_file and self.single_hunk and self.n_fail_to_pass > 0

    def as_row(self) -> dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "repo": self.repo,
            "pr_url": self.pr_url,
            "created_at": self.created_at,
            "docker_image": self.docker_image,
            "n_fail_to_pass": self.n_fail_to_pass,
            "patch_files": self.patch_files,
            "patch_py_files": self.patch_py_files,
            "patch_hunks": self.patch_hunks,
            "patch_added_lines": self.patch_added_lines,
            "patch_removed_lines": self.patch_removed_lines,
            "single_py_file": self.single_py_file,
            "single_hunk": self.single_hunk,
            "dev_easy_eligible": self.dev_easy_eligible,
        }


def patch_shape(patch: str | None) -> dict[str, int]:
    """Compte fichiers, fichiers Python, hunks et lignes ajoutées/retirées du patch."""
    text = patch or ""
    files = RE_DIFF_FILE.findall(text)
    return {
        "files": len(files),
        "py_files": sum(1 for name in files if name.endswith(".py")),
        "hunks": len(RE_HUNK.findall(text)),
        "added": len(RE_ADDED.findall(text)),
        "removed": len(RE_REMOVED.findall(text)),
    }


def full_tasks(paths: list[Path]) -> tuple[list[FullTask], Counter, Counter]:
    """Lit le split complet, applique les filtres d'``eval/inventory.py`` et la forme du patch."""
    rejects: Counter = Counter()
    raw: Counter = Counter()
    tasks: list[FullTask] = []
    for path in paths:
        for row in load_rows(path, COLS_BASE):
            raw["rebench_test"] += 1
            number = instance_pr_number(row["instance_id"])
            url = pr_url(row.get("repo") or "", number)
            created = parse_day(row.get("created_at"))
            base = None
            if url is not None and created is not None:
                base = Task(
                    source="rebench",
                    instance_id=row["instance_id"],
                    repo=row["repo"],
                    pr_url=url,
                    created=created,
                    docker_image=row.get("docker_image") or "",
                    n_fail_to_pass=len(row.get("FAIL_TO_PASS") or []),
                    touches_python=touches_python(row.get("patch")),
                )
            kept = check(base, rejects)
            if kept is None:
                continue
            shape = patch_shape(row.get("patch"))
            tasks.append(
                FullTask(
                    instance_id=kept.instance_id,
                    repo=kept.repo,
                    pr_url=kept.pr_url,
                    created_at=kept.created.isoformat(),
                    docker_image=kept.docker_image,
                    n_fail_to_pass=kept.n_fail_to_pass,
                    patch_files=shape["files"],
                    patch_py_files=shape["py_files"],
                    patch_hunks=shape["hunks"],
                    patch_added_lines=shape["added"],
                    patch_removed_lines=shape["removed"],
                )
            )
    return tasks, rejects, raw


def dedupe(tasks: list[FullTask]) -> list[FullTask]:
    """Garde la première occurrence de chaque URL de PR, ordre (instance_id)."""
    seen: set[str] = set()
    kept: list[FullTask] = []
    for task in sorted(tasks, key=lambda item: item.instance_id):
        if task.pr_url not in seen:
            seen.add(task.pr_url)
            kept.append(task)
    return kept


def frozen_ids_and_urls() -> tuple[set[str], set[str]]:
    """Identifiants et URL de PR des six ensembles figés (lus, jamais modifiés)."""
    ids: set[str] = set()
    urls: set[str] = set()
    for name in FROZEN_SETS:
        path = SETS_DIR / name
        if not path.exists():
            continue
        for instance_id in path.read_text(encoding="utf-8").split():
            ids.add(instance_id)
            number = instance_pr_number(instance_id)
            if number is None:
                continue
            repo = instance_id[: instance_id.rfind("-")].replace("__", "/")
            url = pr_url(repo, number)
            if url:
                urls.add(url)
    return ids, urls


def select_dev_easy(pool: list[FullTask]) -> list[FullTask]:
    """40 tâches faciles, déterministes : graine 42, au plus 3 par dépôt, hors ensembles figés."""
    frozen, frozen_urls = frozen_ids_and_urls()
    candidates = [
        task
        for task in pool
        if task.dev_easy_eligible
        and task.instance_id not in frozen
        and task.pr_url not in frozen_urls
    ]
    ordered = sorted(candidates, key=lambda task: task.instance_id)
    random.Random(DEV_EASY_SEED).shuffle(ordered)
    chosen: list[FullTask] = []
    per_repo: Counter = Counter()
    for task in ordered:
        if per_repo[task.repo] >= DEV_EASY_MAX_PER_REPO:
            continue
        chosen.append(task)
        per_repo[task.repo] += 1
        if len(chosen) == DEV_EASY_SIZE:
            break
    if len(chosen) != DEV_EASY_SIZE:
        raise RuntimeError(f"dev_easy : {len(chosen)} tâches trouvées, {DEV_EASY_SIZE} requises")
    return sorted(chosen, key=lambda task: task.instance_id)


def summarize(tasks: list[FullTask]) -> dict[str, Any]:
    def by(key: Any) -> dict[str, int]:
        return dict(sorted(Counter(str(key(task)) for task in tasks).items()))

    return {
        "total": len(tasks),
        "depots_distincts": len({task.repo for task in tasks}),
        "par_mois": by(lambda task: task.created_at[:7]),
        "par_depot": by(lambda task: task.repo),
        "par_nombre_de_f2p": by(lambda task: task.n_fail_to_pass),
        "patch_un_seul_fichier_python": sum(1 for task in tasks if task.single_py_file),
        "patch_un_seul_hunk": sum(1 for task in tasks if task.single_hunk),
        "dev_easy_eligible": sum(1 for task in tasks if task.dev_easy_eligible),
    }


def write_dev_easy(tasks: list[FullTask]) -> str:
    data = ("\n".join(task.instance_id for task in tasks) + "\n").encode("utf-8")
    DEV_EASY_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEV_EASY_PATH.write_bytes(data)
    return sha256_bytes(data)


def write_outputs(
    tasks: list[FullTask], rejects: Counter, raw: Counter, out_dir: Path
) -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [task.as_row() for task in tasks]
    table = pa.Table.from_pylist(rows) if rows else pa.table({})
    metadata_path = out_dir / "rebench_full_metadata.parquet"
    pq.write_table(table, metadata_path)
    report: dict[str, Any] = {
        "source": {"repo": REBENCH_REPO, "revision": REBENCH_REV, "fichiers": FULL_FILES},
        "cause_du_6542": (
            "eval/inventory.py lit data/filtered-00000-of-00001.parquet (split filtered, "
            "6 542 tâches, sous-ensemble curé) et non data/test-*.parquet (split test, "
            "21 336 tâches, jeu complet) à la même révision."
        ),
        "lignes_brutes": dict(raw),
        "rejets": dict(rejects),
        "eligibles_avant_dedoublonnage": len(tasks),
        "pool": summarize(tasks),
        "sha256": {
            "rebench_full_metadata.parquet": sha256_file(metadata_path),
        },
    }
    report_path = out_dir / "rebench_full_report.json"
    report_path.write_bytes(
        (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    return report


def build(out_dir: Path = OUT_DIR, *, write_dev: bool = False) -> dict[str, Any]:
    """Télécharge (si besoin), filtre le split complet et écrit les métadonnées."""
    paths = download(REBENCH_REPO, REBENCH_REV, FULL_FILES)
    eligible, rejects, raw = full_tasks(paths)
    pool = dedupe(eligible)
    report = write_outputs(pool, rejects, raw, out_dir)
    report["eligibles_avant_dedoublonnage"] = len(eligible)
    report["doublons_pr_retires"] = len(eligible) - len(pool)
    report["pool"] = summarize(pool)

    dev_easy = select_dev_easy(pool)
    report["dev_easy"] = {
        "graine": DEV_EASY_SEED,
        "taille": len(dev_easy),
        "criteres": (
            "patch = 1 fichier .py + 1 hunk ; >=1 FAIL_TO_PASS ; docker_image declaree ; "
            "aucune tache des 6 ensembles figes (instance_id et URL de PR) ; <=3 par depot"
        ),
        "repartition": {
            "depots_distincts": len({task.repo for task in dev_easy}),
            "par_depot": dict(sorted(Counter(task.repo for task in dev_easy).items())),
            "par_mois": dict(sorted(Counter(task.created_at[:7] for task in dev_easy).items())),
        },
    }
    if write_dev:
        report["dev_easy"]["sha256"] = write_dev_easy(dev_easy)
    report_path = out_dir / "rebench_full_report.json"
    report_path.write_bytes(
        (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--write-dev-easy",
        action="store_true",
        help="écrire eval/sets/dev_easy.txt (40 tâches, graine 42)",
    )
    parser.add_argument("--out", type=Path, default=OUT_DIR, help="dossier de sortie")
    args = parser.parse_args()
    result = build(args.out, write_dev=args.write_dev_easy)
    print(json.dumps(result, indent=2, ensure_ascii=False))
