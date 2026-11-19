"""Prépare les données hors ligne de la démo (à lancer une fois, avec réseau).

Crée dans data/demo/ :
- urllib3/          clone complet du dépôt, positionné sur le commit de base de la tâche ;
- issue_<id>.txt    texte de l'issue (problem_statement) ;
- PROVENANCE.txt    identifiant de tâche, dépôt, commit de base, date de préparation.

Usage : uv run python -m scripts.prepare_demo
"""

from __future__ import annotations

import subprocess
from datetime import date
from pathlib import Path

from eval.localize_bm25 import load_tasks

from autodebug.config import DATA_DIR

DEMO_ID = "urllib3__urllib3-3527"  # tâche de tuning.txt, dépôt petit (81 fichiers .py)
DEMO_DIR = DATA_DIR / "demo"


def prepare() -> Path:
    task = load_tasks([DEMO_ID])[DEMO_ID]
    repo_dir = DEMO_DIR / "urllib3"
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    if not (repo_dir / ".git").exists():
        subprocess.run(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "clone",
                f"https://github.com/{task['repo']}.git",
                str(repo_dir),
            ],
            check=True,
        )
    subprocess.run(
        ["git", "-c", "core.autocrlf=false", "checkout", "-q", "-f", task["base_commit"]],
        cwd=repo_dir,
        check=True,
    )
    issue = DEMO_DIR / f"issue_{DEMO_ID}.txt"
    issue.write_text(task["problem_statement"] or "", encoding="utf-8", newline="\n")
    (DEMO_DIR / "PROVENANCE.txt").write_text(
        f"tache: {DEMO_ID}\ndepot: {task['repo']}\ncommit_base: {task['base_commit']}\n"
        f"prepare_le: {date.today().isoformat()}\n",
        encoding="utf-8",
        newline="\n",
    )
    return repo_dir


if __name__ == "__main__":
    path = prepare()
    print(f"démo prête : {path}")
