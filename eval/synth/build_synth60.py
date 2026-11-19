"""L2 (pilote) : construit 60 mutants répartis entre les 4 dépôts et les 6 opérateurs.

- Quotas : 15 mutants par dépôt, 10 par opérateur (plafond souple).
- Checkpoint : eval/synth/build_log.jsonl (une ligne par site évalué). Relance : sites déjà
  évalués sautés ; cas déjà écrits réutilisés.
- Progression : « n/60 » et temps restant estimé d'après le temps réel par mutant accepté.
- Fige eval/sets/synth60.txt (ids des cas, graine 42) et son SHA-256 une fois 60 cas obtenus.

Usage : uv run python -m eval.synth.build_synth60
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from eval.inventory import SEED, SETS_DIR
from eval.synth.mutate import (
    evaluate_site,
    sample_sites,
    write_case,
)

ROOT = Path(__file__).resolve().parents[2]
REPOS_JSON = ROOT / "eval" / "synth" / "repos.json"
CLONES = ROOT / "data" / "synth" / "repos"
VENVS = ROOT / "data" / "synth"
CASES = ROOT / "eval" / "synth" / "cases"
LOG = ROOT / "eval" / "synth" / "build_log.jsonl"
SET_FILE = SETS_DIR / "synth60.txt"
TARGET = 60
PER_LIBRARY = 15
PER_OPERATOR = 10


def _load_repos() -> list[dict]:
    return json.loads(REPOS_JSON.read_text(encoding="utf-8"))["depots"]


def _site_key(lib: str, site) -> str:
    return f"{lib}|{site.file}|{site.function}|{site.op}|{site.lineno}|{site.detail}"


def _read_log() -> tuple[set[str], list[dict]]:
    if not LOG.exists():
        return set(), []
    rows = [json.loads(x) for x in LOG.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {r["key"] for r in rows}, rows


def _append(row: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    rng_seed = SEED
    repos = _load_repos()
    done_keys, rows = _read_log()
    accepted = [r for r in rows if r.get("accepted")]
    lib_count = Counter(r["library"] for r in accepted)
    op_count = Counter(r["operator"] for r in accepted)
    case_index = Counter(r["library"] for r in accepted)
    durations: list[float] = []
    print(f"[reprise] {len(accepted)}/{TARGET} cas déjà acceptés", flush=True)

    for dep in repos:
        if len(accepted) >= TARGET:
            break
        name = dep["nom"]
        clean = CLONES / name
        venv_python = VENVS / f"venv-{name}" / "Scripts" / "python.exe"
        rng = random.Random(f"{rng_seed}-{name}")
        candidates = sample_sites(clean, rng)
        for rel, source, site in candidates:
            if lib_count[name] >= PER_LIBRARY:
                break
            if len(accepted) >= TARGET:
                break
            if op_count[site.op] >= PER_OPERATOR:
                continue
            key = _site_key(name, site)
            if key in done_keys:
                continue
            started = time.perf_counter()
            mutant = evaluate_site(clean, name, dep["commit"], venv_python, site, source)
            dt = time.perf_counter() - started
            durations.append(dt)
            row = {
                "key": key,
                "library": name,
                "operator": site.op,
                "file": rel,
                "function": site.function,
                "lineno": site.lineno,
                "detail": site.detail,
                "accepted": mutant is not None,
                "seconds": round(dt, 2),
            }
            if mutant is not None:
                case_index[name] += 1
                originals = {
                    rel2: (clean / rel2).read_text(encoding="utf-8")
                    for rel2 in {f["fichier"] for f in mutant.failing}
                }
                case = write_case(CASES, mutant, originals, case_index[name])
                row["case"] = case.name
                accepted.append(row)
                lib_count[name] += 1
                op_count[site.op] += 1
            _append(row)
            done_keys.add(key)
            rows.append(row)
            avg = sum(durations) / len(durations)
            remaining = TARGET - len(accepted)
            # estimation : temps moyen par site évalué, rapporté au taux d'acceptation observé
            rate = sum(1 for r in rows if r.get("accepted")) / max(1, len(rows))
            eta_min = (remaining / max(rate, 1e-3)) * avg / 60
            print(
                f"[{len(accepted)}/{TARGET}] {name} {site.op} {site.function} : "
                f"{'ACCEPTÉ' if mutant else 'rejeté'} ({dt:.1f} s) ; reste ~{eta_min:.0f} min",
                flush=True,
            )

    if len(accepted) < TARGET:
        print(
            f"INCOMPLET : {len(accepted)}/{TARGET}. Quotas : {dict(lib_count)} {dict(op_count)}",
            flush=True,
        )
        return 1
    ids = sorted(r["case"] for r in accepted if r.get("accepted"))[:TARGET]
    body = ("\n".join(ids) + "\n").encode("utf-8")
    SET_FILE.write_bytes(body)
    print(
        f"figé : {SET_FILE} sha256={hashlib.sha256(body).hexdigest()} ({len(ids)} cas)", flush=True
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
