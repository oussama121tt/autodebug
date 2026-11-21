"""Inventaire des tâches Python (SWE-rebench, SWE-bench-Live, SWE-rebench-leaderboard).

Métadonnées uniquement : aucune image Docker n'est téléchargée ni lancée.

Règles :
- tâche Python = le patch de référence modifie au moins un fichier ``.py`` ;
- tâche retenue = URL de PR connue, ``FAIL_TO_PASS`` non vide, champ ``docker_image`` renseigné ;
- dédoublonnage par URL de PR : première occurrence dans l'ordre (source, instance_id) ;
- tirages à graine fixe (``SEED``) sur des listes triées : déterministes ;
- ``tuning.txt`` est figé (hash épinglé, jamais retiré ni re-tiré) ;
- les trois autres ensembles sont tirés dans l'ordre final -> compare -> ablation, disjoints ;
- tout ou rien : si un ensemble n'a pas assez de tâches, aucun fichier n'est écrit et le rapport
  donne les effectifs. Les règles ne changent jamais en silence.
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

from autodebug.config import DATA_DIR

SEED = 42
REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = DATA_DIR / "raw"
SETS_DIR = REPO_ROOT / "eval" / "sets"

# Dépôts Hugging Face officiels, révisions épinglées (relevées le 2026-11-19).
REBENCH_REPO = "nebius/SWE-rebench"
REBENCH_REV = "89cdfbab4ab1bd8f5a658bb212d1b63624f4f881"
REBENCH_FILES = ["data/filtered-00000-of-00001.parquet"]
LIVE_REPO = "SWE-bench-Live/SWE-bench-Live"
LIVE_REV = "babb27e45e072219195db7a744bbf0d3c1a36e56"
LIVE_FILES = ["data/full-00000-of-00002.parquet", "data/full-00001-of-00002.parquet"]
LEADERBOARD_REPO = "nebius/SWE-rebench-leaderboard"
LEADERBOARD_REV = "34d5a58864acf91613740a09ec5d205228dcfa39"
LEADERBOARD_FILES = [
    *(f"data/2025_{m:02d}-00000-of-00001.parquet" for m in range(1, 13)),
    *(f"data/2026_{m:02d}-00000-of-00001.parquet" for m in range(1, 4)),
]  # splits mensuels 2025_01 .. 2026_03 ; le split "test" n'est pas utilisé

# Fenêtres (created_at, inclusives sauf mention contraire).
TUNING_BEFORE = date(2026, 3, 2)  # tuning : < 2026-03-02 (figé)
FINAL_FROM = date(2026, 3, 2)  # final : >= 2026-03-02
JAN_FEB_START = date(2026, 1, 1)  # repli de compare : janvier-février 2026
JAN_FEB_END = date(2026, 2, 28)
ABLATION_FROM = date(2025, 10, 1)  # ablation : 2025-10-01 .. 2026-03-01
ABLATION_TO = date(2026, 3, 1)

TUNING_SHA256 = "8f69332b84f3c36f0fc8c9de732aa0cbe3a61fd8bd5559b4734d88a71fef5dee"
SIZES = {"final.txt": 80, "compare.txt": 20, "ablation.txt": 60}

PY_FILE_RE = re.compile(r"^diff --git a/(\S+)", re.MULTILINE)
RE_INSTANCE_NUMBER = re.compile(r"^.+__.+-(\d+)$")
COLS_BASE = ["instance_id", "repo", "created_at", "patch", "FAIL_TO_PASS", "docker_image"]
COLS_LIVE = [*COLS_BASE, "pull_number"]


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


def instance_pr_number(instance_id: str) -> str | None:
    """SWE-rebench et le leaderboard n'ont pas de colonne PR : numéro = suffixe de instance_id."""
    match = RE_INSTANCE_NUMBER.match(instance_id or "")
    return match.group(1) if match else None


def parse_day(value: Any) -> date | None:
    """Accepte une chaîne 'YYYY-MM-DD ...' ou un objet datetime/date."""
    if value is None:
        return None
    if hasattr(value, "date"):
        return value.date()
    try:
        return date.fromisoformat(str(value)[:10])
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


def check(task: Task | None, rejects: Counter) -> Task | None:
    """Applique les règles d'éligibilité ; une seule raison de rejet par tâche."""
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


def dedupe_by_pr(tasks: list[Task]) -> list[Task]:
    """Garde la première occurrence de chaque URL de PR, dans un ordre déterministe."""
    seen: set[str] = set()
    kept: list[Task] = []
    for task in sorted(tasks, key=lambda t: (t.source, t.instance_id)):
        if task.pr_url not in seen:
            seen.add(task.pr_url)
            kept.append(task)
    return kept


def sample(candidates: list[Task], size: int, seed: int = SEED) -> list[Task]:
    """Tirage déterministe : liste triée puis échantillon à graine fixe."""
    ordered = sorted(candidates, key=lambda t: (t.source, t.instance_id))
    return random.Random(seed).sample(ordered, size)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


class FrozenSetError(RuntimeError):
    """Un ensemble figé existe avec un hash différent : refus d'écrasement sans --force."""


def guard_frozen(path: Path, data: bytes, force: bool = False) -> str:
    """Renvoie le SHA-256 de ``data`` ; lève FrozenSetError si ``path`` existe avec un autre hash.

    Un fichier identique (même hash) peut toujours être réécrit. ``force`` autorise l'écrasement.
    """
    digest = sha256_bytes(data)
    if path.exists() and not force and sha256_file(path) != digest:
        raise FrozenSetError(
            f"{path} existe avec un SHA-256 différent ; refus d'écraser un ensemble figé "
            "(relancer avec --force pour l'écraser explicitement)"
        )
    return digest


def write_ids(path: Path, tasks: list[Task], force: bool = False) -> str:
    """Écrit un ensemble (une tâche par ligne, LF explicite) et renvoie son SHA-256."""
    data = ("\n".join(t.instance_id for t in tasks) + "\n").encode("utf-8")
    digest = guard_frozen(path, data, force)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return digest


def summarize(tasks: list[Task]) -> dict[str, Any]:
    def by(key: Any) -> dict[str, int]:
        return dict(sorted(Counter(str(key(t)) for t in tasks).items()))

    return {
        "total": len(tasks),
        "par_source": by(lambda t: t.source),
        "par_mois": by(lambda t: t.created.strftime("%Y-%m")),
        "depots_distincts": len({t.repo for t in tasks}),
    }


def load_rows(path: Path, columns: list[str]) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    present = pq.read_schema(path).names
    return pq.read_table(path, columns=[c for c in columns if c in present]).to_pylist()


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


def collect(sources: list[tuple[str, list[Path]]]) -> tuple[list[Task], Counter, Counter]:
    """Lit chaque source ; renvoie tâches éligibles, rejets et décompte brut par source."""
    rejects: Counter = Counter()
    raw_counts: Counter = Counter()
    eligible: list[Task] = []
    for source, files in sources:
        cols = COLS_LIVE if source == "live" else COLS_BASE
        for path in files:
            for row in load_rows(path, cols):
                raw_counts[source] += 1
                if source == "live":
                    number = row.get("pull_number")
                else:
                    number = instance_pr_number(row["instance_id"])
                task = check(task_from_row(source, row, number), rejects)
                if task is not None:
                    eligible.append(task)
    return eligible, rejects, raw_counts


def plan_sets(pool: list[Task], excluded: set[str]) -> dict[str, Any]:
    """Calcule les ensembles en mémoire, sans rien écrire. Renvoie le plan et les effectifs.

    ``excluded`` = identifiants déjà réservés (ex. tuning.txt figé) : jamais réutilisés.
    """
    used: set[str] = set(excluded)
    plan: dict[str, Any] = {}

    late = [t for t in pool if t.created >= FINAL_FROM]
    plan["disponibles_>=2026-03-02"] = len(late)
    final_size = SIZES["final.txt"]
    if len(late) < final_size:
        plan["bloquant"] = f"final : {len(late)} tâches >= 2026-03-02, {final_size} requises"
        return plan
    final = sample(late, final_size)
    used.update(t.instance_id for t in final)
    plan["final.txt"] = final

    compare_size = SIZES["compare.txt"]
    rest_late = [t for t in late if t.instance_id not in used]
    jan_feb = [
        t for t in pool if JAN_FEB_START <= t.created <= JAN_FEB_END and t.instance_id not in used
    ]
    take_late = rest_late if len(rest_late) <= compare_size else sample(rest_late, compare_size)
    missing = compare_size - len(take_late)
    if len(jan_feb) < missing:
        plan["bloquant"] = (
            f"compare : {len(take_late)} taches >= 2026-03-02 et {len(jan_feb)} en "
            f"janvier-fevrier, {compare_size} requises"
        )
        return plan
    take_jf = sample(jan_feb, missing) if missing > 0 else []
    compare = take_late + take_jf
    used.update(t.instance_id for t in compare)
    plan["compare.txt"] = compare
    plan["compare_origine"] = {">=2026-03-02": len(take_late), "2026-01/02": len(take_jf)}
    plan["disponibles_compare_late_apres_final"] = len(rest_late)

    ablation_size = SIZES["ablation.txt"]
    ablation_pool = [
        t for t in pool if ABLATION_FROM <= t.created <= ABLATION_TO and t.instance_id not in used
    ]
    plan["disponibles_ablation"] = len(ablation_pool)
    if len(ablation_pool) < ablation_size:
        plan["bloquant"] = f"ablation : {len(ablation_pool)} disponibles, {ablation_size} requises"
        return plan
    plan["ablation.txt"] = sample(ablation_pool, ablation_size)
    return plan


def load_pool() -> tuple[list[Task], Counter, Counter]:
    """Pool éligible dédoublonné, reconstruit à l'identique de J2 (sources épinglées)."""
    sources = [
        ("rebench", download(REBENCH_REPO, REBENCH_REV, REBENCH_FILES)),
        ("live", download(LIVE_REPO, LIVE_REV, LIVE_FILES)),
        ("leaderboard", download(LEADERBOARD_REPO, LEADERBOARD_REV, LEADERBOARD_FILES)),
    ]
    eligible, rejects, raw = collect(sources)
    return dedupe_by_pr(eligible), rejects, raw


def build(out_dir: Path = SETS_DIR, *, freeze: bool = True, force: bool = False) -> dict[str, Any]:
    """Construit le pool, calcule les ensembles et écrit rapport + ensembles si ``freeze``."""
    sources = [
        ("rebench", download(REBENCH_REPO, REBENCH_REV, REBENCH_FILES)),
        ("live", download(LIVE_REPO, LIVE_REV, LIVE_FILES)),
        ("leaderboard", download(LEADERBOARD_REPO, LEADERBOARD_REV, LEADERBOARD_FILES)),
    ]
    eligible, rejects, raw = collect(sources)
    pool = dedupe_by_pr(eligible)
    by_pr: dict[str, set[str]] = {}
    for t in eligible:
        by_pr.setdefault(t.pr_url, set()).add(t.source)
    tuning_path = out_dir / "tuning.txt"
    tuning_ok = verify_tuning(tuning_path)
    tuning_ids = set(tuning_path.read_text(encoding="utf-8").split()) if tuning_ok else set()
    plan = plan_sets(pool, tuning_ids)
    report: dict[str, Any] = {
        "tuning_hash_verifie": tuning_ok,
        "tuning_ids_exclus_des_autres": len(tuning_ids),
        "seed": SEED,
        "sources": {
            REBENCH_REPO: REBENCH_REV,
            LIVE_REPO: LIVE_REV,
            LEADERBOARD_REPO: LEADERBOARD_REV,
        },
        "lignes_brutes": dict(raw),
        "rejets": dict(rejects),
        "eligibles_avant_dedoublonnage": len(eligible),
        "prs_presents_dans_plusieurs_sources": sum(1 for s in by_pr.values() if len(s) > 1),
        "doublons_pr_retires": len(eligible) - len(pool),
        "pool": summarize(pool),
        "disponibilite": {k: v for k, v in plan.items() if k.startswith("disponibles")},
        "frozen": False,
        "ensembles": {},
    }
    if "bloquant" in plan:
        report["bloquant"] = plan["bloquant"]
    elif not tuning_ok:
        report["bloquant"] = "tuning.txt absent ou hash different : rien n'est ecrit"
    else:
        report["frozen"] = freeze
        report["ensembles"] = _describe(plan)
        if freeze:
            _write_all(out_dir, plan, report["ensembles"], force=force)
    out_dir.mkdir(parents=True, exist_ok=True)
    body = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    (out_dir / "inventory_report.json").write_bytes(body.encode("utf-8"))
    return report


def _describe(plan: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "tuning.txt": {"statut": "fige (inchange, hash verifie)", "sha256": TUNING_SHA256}
    }
    for name in ("final.txt", "compare.txt", "ablation.txt"):
        tasks = plan[name]
        out[name] = {"taille": len(tasks), "stats": summarize(tasks)}
    out["compare.txt"]["origine"] = plan["compare_origine"]
    return out


def _write_all(
    out_dir: Path, plan: dict[str, Any], described: dict[str, Any], *, force: bool = False
) -> None:
    names = ("final.txt", "compare.txt", "ablation.txt")
    # tout ou rien : tous les hash sont vérifiés avant la première écriture
    for name in names:
        data = ("\n".join(t.instance_id for t in plan[name]) + "\n").encode("utf-8")
        guard_frozen(out_dir / name, data, force)
    for name in names:
        described[name]["sha256"] = write_ids(out_dir / name, plan[name], force)


def verify_tuning(path: Path) -> bool:
    return path.exists() and sha256_file(path) == TUNING_SHA256


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--force",
        action="store_true",
        help="écraser un ensemble figé dont le SHA-256 diffère (refusé sinon)",
    )
    args = parser.parse_args()
    print(json.dumps(build(force=args.force), indent=2, ensure_ascii=False))
