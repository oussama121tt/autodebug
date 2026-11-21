"""Vérifie les cas acceptés avec le classement actuel (classify_run) : tests réellement exécutés et
échecs lisibles identiques à meta.json.

Pour chaque cas : dépôt visible (materialize), fichier de test caché remis à sa place (il contient
les tests en échec), suite lancée comme dans l'évaluation. Verdict : OK si le code de sortie est 0
ou 1, si au moins un test est exécuté et si l'ensemble des échecs lus = meta.json["failing"].

Usage : uv run python -m eval.synth.verify_cases <bibliothèque>
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from eval.synth.mutate import classify_run, materialize

from autodebug.config import DATA_DIR

ROOT = Path(__file__).resolve().parents[2]
CASES = DATA_DIR / "synth" / "cases"
CLONES = DATA_DIR / "synth" / "repos"
VENVS = DATA_DIR / "synth"
WORK = DATA_DIR / "synth" / "work"
JOURNAL = ROOT / "eval" / "synth" / "build_log.jsonl"


def accepted_cases(library: str) -> list[str]:
    rows = [json.loads(x) for x in JOURNAL.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r["case"] for r in rows if r.get("accepted") and r["library"] == library]


def verify(case_name: str, library: str) -> dict:
    case = CASES / case_name
    meta = json.loads((case / "meta.json").read_text(encoding="utf-8"))
    work = materialize(case, CLONES / library, WORK / case_name)
    for hidden in (case / "oracle" / "hidden").glob("*.py"):
        for rel in {
            f["fichier"] for f in meta["failing"] if Path(f["fichier"]).name == hidden.name
        }:
            (work / rel).write_text(hidden.read_text(encoding="utf-8"), encoding="utf-8")
    python = str((VENVS / f"venv-{library}" / "Scripts" / "python.exe").resolve())
    res = subprocess.run(
        [python, "-m", "pytest", "-q", "-rfE", "--tb=short", "-p", "no:cacheprovider"],
        cwd=work,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    failing, err = classify_run(res.returncode, res.stdout + res.stderr)
    expected = {(f["fichier"], f["test"]) for f in meta["failing"]}
    got = set(failing)
    ok = err is None and got == expected
    return {
        "cas": case_name,
        "rc": res.returncode,
        "erreur": err,
        "attendus": len(expected),
        "lus": len(got),
        "identiques": got == expected,
        "verdict": "OK" if ok else "ECHEC",
    }


def main() -> int:
    library = sys.argv[1]
    results = [verify(c, library) for c in accepted_cases(library)]
    for r in results:
        print(json.dumps(r, ensure_ascii=False), flush=True)
    ok = sum(r["verdict"] == "OK" for r in results)
    print(f"{library} : {ok}/{len(results)} cas valides", flush=True)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
