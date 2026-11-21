"""L3 : lance le pipeline complet sur les cas figés de eval/sets/synth60.txt.

- Un sous-processus par cas, limite de 240 s (statut « timeout » si dépassée).
- Pour chaque cas : dépôt visible (materialize), reproduction, localisation (RRF + SBFL),
  explication, patchs SEARCH/REPLACE, validation ; puis CORRECTION : le patch sélectionné est
  appliqué à une copie du dépôt visible, et la suite complète (tests visibles + tests cachés
  oracle/hidden remis à leur place) doit passer.
- Résultats : eval/results/l3/<cas>.json (un fichier par cas, sert de checkpoint) ; la reprise saute
  les cas déjà terminés. Progression « n/N » et temps restant estimé.
- Arrêt à 05:00 heure locale : les cas non terminés sont marqués « non_lance ».

Usage : uv run python -m eval.synth.run_l3            (parent)
        uv run python -m eval.synth.run_l3 --child <cas>   (interne)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from eval.synth.mutate import materialize
from src.autodebug.llm import LLMClient, LLMConfig
from src.autodebug.localize import bm25_ranking
from src.autodebug.pipeline import run_case

from autodebug.config import DATA_DIR

ROOT = Path(__file__).resolve().parents[2]
SET_FILE = ROOT / "eval" / "sets" / "synth60.txt"
CASES = DATA_DIR / "synth" / "cases"
CLONES = DATA_DIR / "synth" / "repos"
VENVS = DATA_DIR / "synth"
WORK = DATA_DIR / "synth" / "work"
# Dossier de résultats (eval/results/<dossier>) : « l3 » pour la passe 2B, autre nom ensuite.
L3_DIR = os.environ.get("AUTODEBUG_L3_DIR", "l3")
RESULTS = ROOT / "eval" / "results" / L3_DIR
CASE_TIMEOUT_S = 240
# Arrêt ferme : « AAAA-MM-JJ HH:MM » (heure locale). Défaut : 20 novembre 2026, 05:00 (passe 2B).
STOP_AT = dt.datetime.strptime(
    os.environ.get("AUTODEBUG_L3_STOP_AT", "2026-11-20 05:00"), "%Y-%m-%d %H:%M"
)


def _python(library: str) -> Path:
    return VENVS / f"venv-{library}" / "Scripts" / "python.exe"


def _rank(items: list[str], function: str, file: str) -> int | None:
    """Rang (1 = premier) du symbole muté ; correspondance sur le nom de fonction et le fichier."""
    short = function.split(".")[-1]
    for i, sym in enumerate(items, start=1):
        if sym.endswith(short) and file.split("/")[-1].removesuffix(".py") in sym:
            return i
    return None


def _apply_patch(repo: Path, edits: list[list[str]]) -> str | None:
    """Applique les SEARCH/REPLACE ; renvoie un message d'erreur ou None. Atomique."""
    contents: dict[str, str] = {}
    for rel, search, replace in edits:
        text = contents.get(rel, (repo / rel).read_text(encoding="utf-8"))
        if text.count(search) != 1:
            return f"SEARCH absent ou non unique dans {rel}"
        contents[rel] = text.replace(search, replace, 1)
    for rel, text in contents.items():
        (repo / rel).write_text(text, encoding="utf-8", newline="\n")
    return None


def _correct(case: Path, work: Path, library: str, edits: list[list[str]]) -> tuple[bool, str]:
    """Correction : patch sélectionné + tests cachés remis en place ; suite complète verte."""
    fixed = work.parent / f"{work.name}-fixed"
    if fixed.exists():
        shutil.rmtree(fixed)
    shutil.copytree(work, fixed)
    err = _apply_patch(fixed, edits)
    if err:
        return False, err
    meta = json.loads((case / "meta.json").read_text(encoding="utf-8"))
    for hidden in (case / "oracle" / "hidden").glob("*.py"):
        for rel in {
            f["fichier"] for f in meta["failing"] if Path(f["fichier"]).name == hidden.name
        }:
            (fixed / rel).write_text(hidden.read_text(encoding="utf-8"), encoding="utf-8")
    res = subprocess.run(
        [str(_python(library)), "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=fixed,
        capture_output=True,
        text=True,
        timeout=CASE_TIMEOUT_S,
        check=False,
    )
    shutil.rmtree(fixed, ignore_errors=True)
    return res.returncode == 0, f"pytest rc={res.returncode}"


def child(case_name: str) -> int:
    case = CASES / case_name
    meta = json.loads((case / "meta.json").read_text(encoding="utf-8"))
    library = meta["library"]
    work = materialize(case, CLONES / library, WORK / case_name)
    llm = LLMClient(LLMConfig(max_tokens=1500), log_path=RESULTS / "llm_journal.jsonl")
    started = time.perf_counter()
    final, steps = run_case(
        case, llm, repo=work, issue_file=case / "issue.txt", python=str(_python(library))
    )
    seconds = time.perf_counter() - started
    issue = (case / "issue.txt").read_text(encoding="utf-8")
    cands = [c["file"] + "::" + c["symbol"] for c in final.get("candidates", [])]
    bm25 = bm25_ranking(steps.idx, issue, k=20)
    selected = final.get("selected")
    patch = next((p for p in final.get("patches", []) if p["name"] == selected), None)
    correct, detail = (False, "aucun patch sélectionné")
    if patch is not None:
        correct, detail = _correct(case, work, library, patch["edits"])
    out = {
        "case": case_name,
        "library": library,
        "operator": meta["operator"],
        "function": meta["function"],
        "file": meta["file"],
        "status": "ok",
        "graph_status": final.get("status"),
        "reproduit": bool(final.get("repro_ok")),
        "rang_pipeline": _rank(cands, meta["function"], meta["file"]),
        "rang_bm25": _rank(bm25, meta["function"], meta["file"]),
        "patch_selectionne": selected,
        "statut_patch": final.get("statut_patch"),
        "correction": correct,
        "detail_correction": detail,
        "secondes": round(seconds, 1),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{case_name}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )
    return 0


def parent() -> int:
    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    RESULTS.mkdir(parents=True, exist_ok=True)
    durations: list[float] = []
    for n, case_name in enumerate(ids, start=1):
        out_file = RESULTS / f"{case_name}.json"
        if out_file.exists():
            continue
        if dt.datetime.now() >= STOP_AT:
            (RESULTS / f"{case_name}.json").write_text(
                json.dumps({"case": case_name, "status": "non_lance"}), encoding="utf-8"
            )
            continue
        started = time.perf_counter()
        try:
            subprocess.run(
                [sys.executable, "-m", "eval.synth.run_l3", "--child", case_name],
                cwd=ROOT,
                timeout=CASE_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            out_file.write_text(
                json.dumps({"case": case_name, "status": "timeout"}), encoding="utf-8"
            )
        if not out_file.exists():
            out_file.write_text(
                json.dumps({"case": case_name, "status": "erreur"}), encoding="utf-8"
            )
        durations.append(time.perf_counter() - started)
        avg = sum(durations) / len(durations)
        remaining = len(ids) - n
        print(
            f"[{n}/{len(ids)}] {case_name} ; moy. {avg:.0f} s/cas ; "
            f"reste ~{remaining * avg / 60:.0f} min",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        try:
            sys.exit(child(sys.argv[2]))
        except Exception as exc:  # une erreur reste une ligne de résultat, pas un arrêt
            (RESULTS / f"{sys.argv[2]}.json").write_text(
                json.dumps({"case": sys.argv[2], "status": "erreur", "detail": repr(exc)[:300]}),
                encoding="utf-8",
            )
            sys.exit(1)
    sys.exit(parent())
