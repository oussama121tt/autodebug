"""Enchaîne la nuit 2 après la nuit 1, si la nuit 1 finit les 40 tâches avant l'heure limite.

Règle (chef de projet, 23/11/2026) : si les 40 tâches de dev_easy sont terminées avant 05:30, lancer
A1 --f3 secours,fenetres,repro sur dev_easy, sur les mêmes images, avec le même arrêt à 08:00 et des
checkpoints séparés. Sinon, ne rien lancer.

Le script attend la fin du processus de la nuit 1 (ligne de commande contenant
``--f3 secours,fenetres --stop-at``), puis applique la règle ; il journalise sa décision dans
data/e4/e4.log.

Usage : python -m scripts.chain_night2 --limite "2026-11-25 05:30" --stop-at "2026-11-25 08:00"
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SET_FILE = ROOT / "eval" / "sets" / "dev_easy.txt"
DIR_NUIT1 = ROOT / "eval" / "results" / "dev_easy_f3_secours+fenetres"
CONFIG_NUIT2 = "secours,fenetres,repro"
PATTERN_NUIT1 = "--f3 secours,fenetres --stop-at"
LOG = ROOT / "data" / "e4" / "e4.log"


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def decide(
    done: set[str], expected: list[str], now: dt.datetime, limit: dt.datetime
) -> tuple[bool, str]:
    """(lancer la nuit 2 ?, raison). Il faut les 40 checkpoints ET l'heure avant la limite."""
    manquantes = [i for i in expected if i not in done]
    if manquantes:
        return (
            False,
            f"nuit 1 incomplète : {len(expected) - len(manquantes)}/{len(expected)} tâches",
        )
    if now >= limit:
        return False, f"nuit 1 finie à {now:%H:%M}, après la limite {limit:%H:%M}"
    return True, f"nuit 1 finie à {now:%H:%M} avec {len(expected)}/{len(expected)} tâches"


def night1_running() -> bool:
    """Un processus de la nuit 1 (hors enfants ``--child``) tourne-t-il encore ?"""
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and "
        f"$_.CommandLine -like '*{PATTERN_NUIT1}*' }} | Measure-Object | "
        "Select-Object -ExpandProperty Count"
    )
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, check=False
    ).stdout.strip()
    return out.isdigit() and int(out) > 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--limite", required=True, help="heure limite de fin de la nuit 1 (AAAA-MM-JJ HH:MM)"
    )
    ap.add_argument("--stop-at", required=True, help="arrêt propre de la nuit 2")
    ap.add_argument("--attente-s", type=int, default=60)
    a = ap.parse_args()
    limit = dt.datetime.strptime(a.limite, "%Y-%m-%d %H:%M")
    expected = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    log(f"chaîne nuit 2 : attend la nuit 1 ; lance si {len(expected)} tâches avant {a.limite}")
    while night1_running():
        time.sleep(a.attente_s)
    done = {p.stem for p in DIR_NUIT1.glob("*.json")}
    ok, why = decide(done, expected, dt.datetime.now(), limit)
    if not ok:
        log(f"chaîne nuit 2 : PAS de nuit 2 ({why})")
        return 0
    log(f"chaîne nuit 2 : LANCEMENT de la nuit 2 ({why})")
    cmd = [
        sys.executable, "-m", "eval.e4_night", "--ensemble", "dev_easy", "--agents", "a1",
        "--f3", CONFIG_NUIT2, "--stop-at", a.stop_at, "--garder-images-go", "100",
    ]  # fmt: skip
    return subprocess.run(cmd, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
