"""Veille mémoire et avancement pendant la file d'attente (consigne du 25/11/2026).

- RAM libre < 1 Go : crée ``data/PAUSE_AUTRE_AGENT`` (l'autre agent suspend son travail) ;
  au-dessus de 3 Go : le supprime.
- Note la RAM et le disque libres minimaux dans ``data/e4/veille_ram.json``.
- Signale dans ``data/e4/e4.log`` (ligne « VEILLE ») 60 minutes sans aucune ligne nouvelle.

Usage : python -m scripts.veille_ram   (tourne jusqu'à ce qu'on l'arrête)
"""

from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRAPEAU = ROOT / "data" / "PAUSE_AUTRE_AGENT"
ETAT = ROOT / "data" / "e4" / "veille_ram.json"
LOG_E4 = ROOT / "data" / "e4" / "e4.log"
SEUIL_PAUSE_MO = 1024
SEUIL_REPRISE_MO = 3072
SILENCE_S = 3600
PAS_S = 15


def action(ram_mo: int, drapeau_present: bool) -> str | None:
    """« creer », « supprimer » ou rien (hystérésis entre les deux seuils)."""
    if ram_mo < SEUIL_PAUSE_MO and not drapeau_present:
        return "creer"
    if ram_mo > SEUIL_REPRISE_MO and drapeau_present:
        return "supprimer"
    return None


def noter(ligne: str) -> None:
    with LOG_E4.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"[{dt.datetime.now():%H:%M:%S}] {ligne}\n")


def main() -> None:
    from eval.e4_night import free_go, free_ram_mb

    etat = (
        json.loads(ETAT.read_text(encoding="utf-8"))
        if ETAT.exists()
        else {"depuis": dt.datetime.now().isoformat("T", "seconds"), "pauses": 0}
    )
    signale = 0.0
    while True:
        ram, disque = free_ram_mb(), round(free_go(), 1)
        etat["ram_min_mo"] = min(ram, etat.get("ram_min_mo", ram))
        etat["disque_min_go"] = min(disque, etat.get("disque_min_go", disque))
        etat["ram_mo"], etat["disque_go"] = ram, disque
        etat["maj"] = dt.datetime.now().isoformat("T", "seconds")
        geste = action(ram, DRAPEAU.exists())
        if geste == "creer":
            DRAPEAU.write_text(f"RAM libre {ram} Mo à {etat['maj']}\n", encoding="utf-8")
            etat["pauses"] += 1
        elif geste == "supprimer":
            DRAPEAU.unlink(missing_ok=True)
        ETAT.write_text(json.dumps(etat, indent=1) + "\n", encoding="utf-8", newline="\n")
        if LOG_E4.exists():
            age = time.time() - LOG_E4.stat().st_mtime
            if age > SILENCE_S and time.time() - signale > SILENCE_S:
                noter(f"VEILLE : aucune ligne depuis {age / 60:.0f} min (calcul bloqué ?)")
                signale = time.time()
        time.sleep(PAS_S)


if __name__ == "__main__":
    main()
