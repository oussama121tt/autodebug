"""L2 : construit jusqu'à 60 mutants (sélection guidée par la couverture) répartis entre les dépôts.

- Quotas : 15 mutants par dépôt, 10 par opérateur (plafond souple).
- Round-robin : les dépôts sont traités à tour de rôle, un site par dépôt et par tour.
- Sélection : sites dont la ligne est exécutée par un test (carte coverage.py,
  data/synth/cov/<dépôt>.json). Filtre rapide : seules les FONCTIONS de test qui couvrent la ligne
  (identifiants pytest), puis critères (a), (b), (c) inchangés sur la suite complète.
- Checkpoint : eval/synth/build_log.jsonl (une ligne par site évalué, avec motif et filtre).
  Relance : sites déjà évalués sautés ; cas déjà écrits réutilisés.
- Arrêt : 60 cas, ou la date limite passée en paramètre (``--deadline AAAA-MM-JJ HH:MM``, aucune
  par défaut), selon ce qui arrive en premier. Gèle alors eval/sets/synth60.txt avec N cas (même si
  N < 60), graine 42, SHA-256. Un gel refuse d'écraser un fichier existant de hash différent,
  sauf ``--force``.
- Mémoire : refuse de démarrer sous 3 Go de RAM libre ; erreur mémoire = arrêt sans gel, reprise
  possible depuis le journal.

Usage : uv run python -m eval.synth.build_synth60
"""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from eval.inventory import SEED, SETS_DIR, FrozenSetError, guard_frozen
from eval.synth.guided import covering_tests, evaluate_guided, load_coverage_map
from eval.synth.mutate import sample_sites, write_case

from autodebug.config import DATA_DIR

ROOT = Path(__file__).resolve().parents[2]
REPOS_JSON = ROOT / "eval" / "synth" / "repos.json"
CLONES = DATA_DIR / "synth" / "repos"
VENVS = DATA_DIR / "synth"
COVMAPS = DATA_DIR / "synth" / "cov"
CASES = DATA_DIR / "synth" / "cases"
LOG = ROOT / "eval" / "synth" / "build_log.jsonl"
SET_FILE = SETS_DIR / "synth60.txt"
TARGET = 60
PER_LIBRARY = 15
PER_OPERATOR = 10
MIN_FREE_RAM_GB = 3.0
MIN_CASES_WARN = 30
REJECT_NOT_COVERED = "ligne_non_couverte"
FILTER = "fonctions"
# (dépôt, motif) à réévaluer : « aucun échec » rejetés à tort (pytest n'exécutait aucun test,
# identifiants de mixin ; doctests hors filtre). Corrigé par classify_run, refine_map, complet.
REEVALUATE = {
    ("cachetools", "aucun_echec"),
    ("more-itertools", "aucun_echec"),
    ("python-tabulate", "aucun_echec"),
    # échecs de sous-tests (SUBFAILED) lus à tort comme erreur d'outillage avant correction
    ("more-itertools", "erreur_outillage"),
    ("python-tabulate", "erreur_outillage"),
    ("cachetools", "erreur_outillage"),
}


def free_ram_gb() -> float:
    """RAM physique libre (Windows, sans dépendance externe)."""

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    return stat.ullAvailPhys / 1024**3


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


def _freeze(accepted: list[dict], force: bool = False) -> None:
    ids = sorted(r["case"] for r in accepted if r.get("accepted") and r.get("case"))
    body = ("\n".join(ids) + "\n").encode("utf-8")
    digest = guard_frozen(SET_FILE, body, force)  # lève FrozenSetError si hash différent
    SET_FILE.parent.mkdir(parents=True, exist_ok=True)
    SET_FILE.write_bytes(body)
    print(f"figé : {SET_FILE} sha256={digest} N={len(ids)} cas", flush=True)
    if len(ids) < MIN_CASES_WARN:
        print(f"ATTENTION : N={len(ids)} < {MIN_CASES_WARN} cas", flush=True)


def _covered(cmap: dict):
    """Filtre de sélection : seulement les sites dont l'instruction est exécutée par un test."""
    return lambda site: covering_tests(cmap, site) is not None


def _eligible(site, lib_count, op_count, name) -> bool:
    return lib_count[name] < PER_LIBRARY and op_count[site.op] < PER_OPERATOR


def main(deadline: dt.datetime | None = None, force: bool = False) -> int:
    if free_ram_gb() < MIN_FREE_RAM_GB:
        print(f"arrêt : moins de {MIN_FREE_RAM_GB} Go de RAM libre", flush=True)
        return 3
    repos = _load_repos()
    done_keys, rows = _read_log()
    # réévaluation ciblée : sites rejetés à tort (erreur d'outillage avant correction) ;
    # les anciennes lignes restent dans le journal, les nouvelles portent « reevaluation ».
    reeval_keys = {r["key"] for r in rows if (r["library"], r.get("motif")) in REEVALUATE}
    done_keys -= reeval_keys
    accepted = [r for r in rows if r.get("accepted")]
    lib_count = Counter(r["library"] for r in accepted)
    op_count = Counter(r["operator"] for r in accepted)
    case_index = Counter(r["library"] for r in accepted)
    reasons = Counter(r.get("motif", "non_journalise") for r in rows if not r.get("accepted"))
    fin = f"{deadline:%Y-%m-%d %H:%M}" if deadline else "sans date limite"
    print(f"[reprise] {len(accepted)}/{TARGET} cas déjà acceptés ; fin : {fin}", flush=True)

    # une file de candidats par dépôt, en ordre déterministe (graine 42)
    queues: list[dict] = []
    for dep in repos:
        name = dep["nom"]
        cmap_path = COVMAPS / f"{name}.json"
        if not cmap_path.exists():
            print(f"[{name}] carte de couverture absente, dépôt ignoré", flush=True)
            continue
        rng = random.Random(f"{SEED}-{name}")
        cmap = load_coverage_map(cmap_path)
        queues.append(
            {
                "name": name,
                "commit": dep["commit"],
                "clean": CLONES / name,
                "venv": VENVS / f"venv-{name}" / "Scripts" / "python.exe",
                "cmap": cmap,
                "cands": iter(sample_sites(CLONES / name, rng, keep=_covered(cmap))),
            }
        )

    durations: list[float] = []
    stopped = ""
    active = list(queues)
    while active and not stopped and len(accepted) < TARGET:
        for q in list(active):  # round-robin : un site par dépôt et par tour
            name = q["name"]
            pick = None
            for rel, source, site in q["cands"]:
                key = _site_key(name, site)
                if key in done_keys or not _eligible(site, lib_count, op_count, name):
                    continue
                pick = (rel, source, site, key)
                break
            if pick is None:
                active.remove(q)
                continue
            if deadline is not None and dt.datetime.now() >= deadline:
                stopped = "date limite"
                break
            if free_ram_gb() < MIN_FREE_RAM_GB:
                stopped = f"RAM libre sous {MIN_FREE_RAM_GB} Go"
                break
            rel, source, site, key = pick
            cover = covering_tests(q["cmap"], site)
            started = time.perf_counter()
            try:
                if cover is None:
                    mutant, motif = None, REJECT_NOT_COVERED
                else:
                    mutant, motif = evaluate_guided(
                        q["clean"], name, q["commit"], q["venv"], site, source, cover
                    )
            except MemoryError:
                stopped = "erreur mémoire"
                break
            seconds = time.perf_counter() - started
            durations.append(seconds)
            row = {
                "key": key,
                "library": name,
                "operator": site.op,
                "file": rel,
                "function": site.function,
                "lineno": site.lineno,
                "detail": site.detail,
                "accepted": mutant is not None,
                "motif": motif,
                "filtre": FILTER if cover is not None else "-",
                "identifiants_filtre": len(cover) if cover else 0,
                "seconds": round(seconds, 2),
                "reevaluation": key in reeval_keys,
            }
            if mutant is not None:
                case_index[name] += 1
                originals = {
                    rel2: (q["clean"] / rel2).read_text(encoding="utf-8")
                    for rel2 in {f["fichier"] for f in mutant.failing}
                }
                case = write_case(CASES, mutant, originals, case_index[name])
                row["case"] = case.name
                accepted.append(row)
                lib_count[name] += 1
                op_count[site.op] += 1
            else:
                reasons[motif] += 1
            _append(row)
            done_keys.add(key)
            rows.append(row)
            avg = sum(durations) / len(durations)
            remaining = TARGET - len(accepted)
            rate = sum(1 for r in rows if r.get("accepted")) / max(1, len(rows))
            eta_min = (remaining / max(rate, 1e-3)) * avg / 60
            print(
                f"[{len(accepted)}/{TARGET}] {name} {site.op} {site.function} : "
                f"{'ACCEPTÉ' if mutant else 'rejeté (' + motif + ')'} ({seconds:.1f} s) ; "
                f"moy. {avg:.1f} s/site ; reste ~{eta_min:.0f} min",
                flush=True,
            )
            if len(accepted) >= TARGET:
                break

    print(f"motifs de rejet : {dict(reasons)}", flush=True)
    if len(accepted) >= TARGET or stopped == "date limite":
        _freeze(accepted, force)
        return 0
    # arrêt mémoire : checkpoint déjà écrit ligne à ligne, pas de gel, reprise possible
    print(
        f"arrêt sans gel : {stopped or 'fin des candidats'} ; {len(accepted)}/{TARGET} cas",
        flush=True,
    )
    return 3


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="L2 : construction de synth60 (voir docstring).")
    parser.add_argument(
        "--deadline",
        type=_parse_deadline,
        default=None,
        help="date limite d'arrêt, « AAAA-MM-JJ HH:MM » (heure locale) ; absente par défaut",
    )
    parser.add_argument(
        "--force", action="store_true", help="écraser synth60.txt si son hash diffère"
    )
    return parser.parse_args(argv)


def _parse_deadline(text: str) -> dt.datetime:
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"date attendue « AAAA-MM-JJ HH:MM » : {text}") from exc


if __name__ == "__main__":
    args = _parse_args()
    try:
        sys.exit(main(deadline=args.deadline, force=args.force))
    except FrozenSetError as exc:
        print(f"arrêt : {exc}", flush=True)
        sys.exit(4)
