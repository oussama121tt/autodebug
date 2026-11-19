"""Inventaire des tâches Python (SWE-rebench + SWE-bench-Live) et ensembles figés.

Métadonnées uniquement : aucune image Docker n'est téléchargée ni lancée.

Règles (voir README et docs/avancement.md) :
- tâche Python = le patch de référence modifie au moins un fichier ``.py`` ;
- tâche retenue = URL de PR connue, ``FAIL_TO_PASS`` non vide, champ ``docker_image`` renseigné ;
- dédoublonnage par URL de PR (première occurrence dans l'ordre source puis instance_id) ;
- ensembles tirés avec ``random.Random(SEED)`` sur une liste triée : déterministe ;
- un ensemble n'est écrit que si sa fenêtre de dates contient assez de tâches. Sinon le
  rapport l'indique et aucun fichier n'est produit : les règles ne sont jamais changées en silence.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

SEED = 42
REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw"
SETS_DIR = REPO_ROOT / "eval" / "sets"

# Révisions épinglées (dépôts Hugging Face officiels, relevées le 2026-11-19).
REBENCH_REPO = "nebius/SWE-rebench"
REBENCH_REV = "89cdfbab4ab1bd8f5a658bb212d1b63624f4f881"
REBENCH_FILES = ["data/filtered-00000-of-00001.parquet"]
LIVE_REPO = "SWE-bench-Live/SWE-bench-Live"
LIVE_REV = "babb27e45e072219195db7a744bbf0d3c1a36e56"
LIVE_FILES = ["data/full-00000-of-00002.parquet", "data/full-00001-of-00002.parquet"]

TUNING_BEFORE = date(2026, 3, 2)
LATE_AFTER = date(2026, 4, 16)

PY_FILE_RE = re.compile(r"^diff --git a/(\S+)", re.MULTILINE)
RE_REBENCH_ID = re.compile(r"^.+__.+-(\d+)$")


@dataclass(frozen=True)
class Task:
    source: str
    instance_id: str
    repo: str
    pr_url: str
    created: date
    docker_image: str
    n_fail_to_pass: int
    touches_python: bool


def touches_python(patch: str | None) -> bool:
    """Vrai si le patch de référence modifie au moins un fichier .py."""
    files = PY_FILE_RE.findall(patch or "")
    return any(f.endswith(".py") for f in files)


def pr_url(repo: str, number: str | None) -> str | None:
    if not repo or not number or not number.isdigit():
        return None
    return f"https://github.com/{repo}/pull/{int(number)}"


def rebench_pr_number(instance_id: str) -> str | None:
    """SWE-rebench n'a pas de colonne PR : le numéro est le suffixe de instance_id."""
    match = RE_REBENCH_ID.match(instance_id or "")
    return match.group(1) if match else None


def parse_day(value: Any) -> date | None:
    """Accepte une chaîne 'YYYY-MM-DD ...' ou un objet datetime/date."""
    if value is None:
        return None
    if hasattr(value, "date"):
        return value.date()
    text = str(value)[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def task_from_row(source: str, row: dict[str, Any], number: str | None) -> Task | None:
    url = pr_url(row.get("repo") or "", number)
    created = parse_day(row.get("created_at"))
    if url is None or created is None:
        return None
    return Task(
        source=source,
        instance_id=row["instance_id"],
        repo=row["repo"],
        pr_url=url,
        created=created,
        docker_image=row.get("docker_image") or "",
        n_fail_to_pass=len(row.get("FAIL_TO_PASS") or []),
        touches_python=touches_python(row.get("patch")),
    )


def dedupe_by_pr(tasks: list[Task]) -> list[Task]:
    """Garde la première occurrence de chaque URL de PR, dans un ordre déterministe."""
    seen: set[str] = set()
    kept: list[Task] = []
    for task in sorted(tasks, key=lambda t: (t.source, t.instance_id)):
        if task.pr_url in seen:
            continue
        seen.add(task.pr_url)
        kept.append(task)
    return kept


def select(pool: list[Task], size: int, seed: int = SEED) -> list[Task]:
    """Tirage déterministe de ``size`` tâches (liste triée puis échantillon à graine fixe)."""
    ordered = sorted(pool, key=lambda t: (t.source, t.instance_id))
    return random.Random(seed).sample(ordered, size)


def write_set(path: Path, tasks: list[Task]) -> str:
    """Écrit un ensemble (une tâche par ligne, LF) et renvoie son SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(t.instance_id for t in tasks) + "\n"
    data = body.encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_by(tasks: list[Task], key: Any) -> dict[str, int]:
    return dict(sorted(Counter(str(key(t)) for t in tasks).items()))


def summarize(tasks: list[Task]) -> dict[str, Any]:
    return {
        "total": len(tasks),
        "par_source": count_by(tasks, lambda t: t.source),
        "par_mois": count_by(tasks, lambda t: t.created.strftime("%Y-%m")),
        "depots_distincts": len({t.repo for t in tasks}),
    }


def load_rows(path: Path, columns: list[str]) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    present = pq.read_schema(path).names
    cols = [c for c in columns if c in present]
    return pq.read_table(path, columns=cols).to_pylist()


def download(repo: str, revision: str, filenames: list[str]) -> list[Path]:
    """Télécharge les fichiers épinglés dans data/raw/<dépôt> (ignoré par Git)."""
    from huggingface_hub import hf_hub_download

    target = RAW_DIR / repo.replace("/", "__")
    return [
        Path(
            hf_hub_download(
                repo_id=repo,
                filename=name,
                repo_type="dataset",
                revision=revision,
                local_dir=target,
            )
        )
        for name in filenames
    ]


COLS_REBENCH = ["instance_id", "repo", "created_at", "patch", "FAIL_TO_PASS", "docker_image"]
COLS_LIVE = [*COLS_REBENCH, "pull_number"]


def collect_tasks(rebench_files: list[Path], live_files: list[Path]) -> tuple[list[Task], Counter]:
    """Lit les deux sources et renvoie les tâches éligibles plus le décompte des rejets."""
    rejects: Counter = Counter()
    eligible: list[Task] = []
    jobs = [("rebench", f, COLS_REBENCH) for f in rebench_files]
    jobs += [("live", f, COLS_LIVE) for f in live_files]
    for source, path, cols in jobs:
        for row in load_rows(path, cols):
            number = (
                row.get("pull_number")
                if source == "live"
                else rebench_pr_number(row["instance_id"])
            )
            task = _check(task_from_row(source, row, number), rejects)
            if task is not None:
                eligible.append(task)
    return eligible, rejects


def _check(task: Task | None, rejects: Counter) -> Task | None:
    """Applique les règles d'éligibilité et compte chaque rejet (une seule raison par tâche)."""
    if task is None:
        rejects["sans_url_PR_ou_date"] += 1
    elif not task.touches_python:
        rejects["non_python"] += 1
    elif task.n_fail_to_pass == 0:
        rejects["FAIL_TO_PASS_vide"] += 1
    elif not task.docker_image:
        rejects["image_absente"] += 1
    else:
        return task
    return None


def build(out_dir: Path = SETS_DIR) -> dict[str, Any]:
    """Construit le pool, tire les ensembles faisables et écrit le rapport d'inventaire."""
    rebench = download(REBENCH_REPO, REBENCH_REV, REBENCH_FILES)
    live = download(LIVE_REPO, LIVE_REV, LIVE_FILES)
    eligible, rejects = collect_tasks(rebench, live)
    pool = dedupe_by_pr(eligible)
    specs = [
        ("tuning.txt", 20, lambda d: d < TUNING_BEFORE),
        ("compare.txt", 20, lambda d: d > LATE_AFTER),
        ("ablation.txt", 60, lambda d: d > LATE_AFTER),
        ("final.txt", 80, lambda d: d > LATE_AFTER),
    ]
    used: set[str] = set()
    report: dict[str, Any] = {
        "seed": SEED,
        "sources": {
            REBENCH_REPO: REBENCH_REV,
            LIVE_REPO: LIVE_REV,
        },
        "rejets": dict(rejects),
        "eligibles_avant_dedoublonnage": len(eligible),
        "doublons_pr": len(eligible) - len(pool),
        "pool": summarize(pool),
        "ensembles": {},
    }
    for name, size, in_window in specs:
        candidates = [t for t in pool if in_window(t.created) and t.instance_id not in used]
        entry: dict[str, Any] = {"taille_voulue": size, "disponibles": len(candidates)}
        if len(candidates) < size:
            entry["statut"] = "NON FIGE : effectif insuffisant dans la fenetre"
        else:
            chosen = select(candidates, size)
            used.update(t.instance_id for t in chosen)
            digest = write_set(out_dir / name, chosen)
            entry.update(
                statut="fige",
                sha256=digest,
                stats=summarize(chosen),
            )
        report["ensembles"][name] = entry
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "inventory_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))
