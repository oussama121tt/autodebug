"""File d'attente continue des calculs (24 h/24, plus d'arrêt horaire).

Étape « dev_easy » : attend la fin de la passe 1 (A1 --f3 secours,fenetres), la complète si besoin
(reprise sur checkpoints), puis lance la passe 2 (A1 --f3 secours,fenetres,repro) SANS arrêt
horaire, quelle que soit l'heure, et la complète aussi. Chaque calcul s'enchaîne sur le
précédent ; un seul consommateur Podman / GPU à la fois (commandes lancées l'une après l'autre).

Usage : python -m scripts.file_attente dev_easy
"""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SET_DEV_EASY = ROOT / "eval" / "sets" / "dev_easy.txt"
PASSE_1 = "secours,fenetres"
PASSE_2 = "secours,fenetres,repro"
PATTERN_PASSE_1 = "--f3 secours,fenetres --stop-at"  # la passe 1 a été lancée avec un arrêt à 08:00
LOG = ROOT / "data" / "e4" / "e4.log"
MAX_ESSAIS = 3


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def dossier(config: str, ensemble: str = "dev_easy") -> Path:
    return ROOT / "eval" / "results" / f"{ensemble}_f3_{config.replace(',', '+')}"


def complete(done: set[str], expected: list[str]) -> bool:
    """Une passe est complète quand chaque tâche de l'ensemble a son checkpoint."""
    return all(i in done for i in expected)


def checkpoints(config: str) -> set[str]:
    return {p.stem for p in dossier(config).glob("*.json")}


def processus_passe_1_actif() -> bool:
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and "
        f"$_.CommandLine -like '*{PATTERN_PASSE_1}*' }} | Measure-Object | "
        "Select-Object -ExpandProperty Count"
    )
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, check=False
    ).stdout.strip()
    return out.isdigit() and int(out) > 0


def lancer(config: str, ensemble: str = "dev_easy", agents: str = "a1") -> int:
    """e4_night sans arrêt horaire (reprise : les tâches avec checkpoint sont sautées)."""
    cmd = [
        sys.executable, "-m", "eval.e4_night", "--ensemble", ensemble, "--agents", agents,
        "--f3", config, "--sans-arret", "--garder-images-go", "100",
    ]  # fmt: skip
    return subprocess.run(cmd, cwd=ROOT, check=False).returncode


def jusqu_a_complet(config: str, expected: list[str]) -> bool:
    """Relance la passe (reprise) jusqu'à ce que tous les checkpoints existent (MAX_ESSAIS)."""
    for essai in range(1, MAX_ESSAIS + 1):
        if complete(checkpoints(config), expected):
            return True
        log(f"file d'attente : passe {config} (essai {essai}/{MAX_ESSAIS}), sans arrêt horaire")
        lancer(config)
    return complete(checkpoints(config), expected)


def etape_dev_easy() -> int:
    expected = [x for x in SET_DEV_EASY.read_text(encoding="utf-8").split() if x]
    log("file d'attente : attend la fin de la passe 1 (secours,fenetres) de dev_easy")
    while processus_passe_1_actif():
        time.sleep(60)
    if not jusqu_a_complet(PASSE_1, expected):
        log("file d'attente : passe 1 incomplète après 3 essais, ARRÊT (à examiner)")
        return 1
    log("file d'attente : passe 1 TERMINÉE (40/40) ; lancement de la passe 2 (+repro)")
    if not jusqu_a_complet(PASSE_2, expected):
        log("file d'attente : passe 2 incomplète après 3 essais, ARRÊT (à examiner)")
        return 1
    log("file d'attente : passe 2 TERMINÉE (40/40)")
    return 0


def main() -> int:
    etape = sys.argv[1] if len(sys.argv) > 1 else ""
    if etape == "dev_easy":
        return etape_dev_easy()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
