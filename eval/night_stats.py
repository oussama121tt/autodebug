"""Résumé d'une nuit F4 : machine (RAM, disque), incidents, causes d'échec, durées.

Complète ``eval.e4_report`` (résolu, reproduction, Acc@5, IC de Wilson) avec ce qu'il ne donne pas :
RAM libre minimale observée au lancement des agents, espace disque libre minimal après chaque tâche,
incidents du journal ``data/e4/e4.log``, première cause d'échec de chaque tâche.

Usage : python -m eval.night_stats [config]   (défaut : secours,fenetres)
        ex. python -m eval.night_stats secours,fenetres,repro
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
LOG = ROOT / "data" / "e4" / "e4.log"
INCIDENT = re.compile(
    r"erreur d'infrastructure|GARDE-FOU|relancé|injoignable|ARRÊT|interrompue|invalide|"
    r"échéance|Traceback|TimeExceeded|arrêté",
    re.IGNORECASE,
)


def load(config: str) -> dict[str, dict]:
    d = RES / f"dev_easy_f3_{config.replace(',', '+')}"
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))}


def machine(recs: dict[str, dict]) -> dict:
    ram = [
        r["llm_a1"]["ram_libre_mo"]
        for r in recs.values()
        if isinstance(r.get("llm_a1"), dict) and "ram_libre_mo" in r["llm_a1"]
    ]
    disk = [r["libre_go_apres"] for r in recs.values() if "libre_go_apres" in r]
    return {
        "ram_libre_min_mo": min(ram) if ram else "non mesuré",
        "ram_libre_mediane_mo": statistics.median(ram) if ram else "non mesuré",
        "disque_libre_min_go": min(disk) if disk else "non mesuré",
        "disque_libre_dernier_go": disk[-1] if disk else "non mesuré",
    }


def incidents(log_text: str, since: str = "") -> list[str]:
    """Lignes du journal qui signalent un incident (depuis le marqueur ``since`` si donné)."""
    lines = log_text.splitlines()
    if since:
        starts = [i for i, ln in enumerate(lines) if since in ln]
        lines = lines[starts[-1] :] if starts else lines
    return [ln for ln in lines if INCIDENT.search(ln)]


RESTART = re.compile(r"llama-server injoignable|llama-server relancé en contexte")
AGENT_START = re.compile(r": A[01] \(RAM libre (\d+) Mo\)")
RAM_IN_LINE = re.compile(r"RAM libre (\d+) Mo")
MAX_RESTARTS = 2


def restarts(log_text: str, since: str = "") -> dict:
    """Redémarrages de llama-server et RAM libre mesurée juste avant chacun.

    La RAM est lue dans la ligne elle-même quand elle y figure (relance en contexte 16k, ou message
    « injoignable (RAM libre N Mo) » des nuits récentes) ; sinon dans la ligne de lancement de
    l'agent qui suit : ``ensure()`` mesure la RAM AVANT de relancer, puis la journalise là.
    Un redémarrage avant le premier lancement d'agent est le démarrage initial du serveur (arrêté
    avant la nuit) : il est compté à part. Au-delà de ``MAX_RESTARTS`` autres redémarrages :
    problème de mémoire, avec une proposition.
    """
    lines = log_text.splitlines()
    if since:
        starts = [i for i, ln in enumerate(lines) if since in ln]
        lines = lines[starts[-1] :] if starts else lines
    detail: list[dict] = []
    seen_agent = False
    for idx, ln in enumerate(lines):
        if AGENT_START.search(ln):
            seen_agent = True
        if not RESTART.search(ln):
            continue
        m = RAM_IN_LINE.search(ln)
        ram = int(m.group(1)) if m else None
        if ram is None:
            for nxt in lines[idx + 1 : idx + 6]:
                a = AGENT_START.search(nxt)
                if a:
                    ram = int(a.group(1))
                    break
        detail.append(
            {
                "heure": (re.match(r"\[(\d\d:\d\d:\d\d)\]", ln) or [None, "?"])[1],
                "type": "contexte 16k (RAM basse)" if "contexte" in ln else "injoignable",
                "initial": not seen_agent and not detail,
                "ram_libre_avant_mo": ram if ram is not None else "non mesuré",
            }
        )
    autres = [d for d in detail if not d["initial"]]
    probleme = len(autres) > MAX_RESTARTS
    return {
        "redemarrages_total": len(detail),
        "redemarrages_hors_demarrage_initial": len(autres),
        "detail": detail,
        "probleme_memoire": probleme,
        "proposition": (
            "plus de 2 redémarrages : contexte 16k (--Ctx 16384) dès le départ, et/ou "
            "mem_limit du conteneur plus bas (MEM_LIMIT = 2g), pour libérer de la RAM"
            if probleme
            else "aucune : pas plus de 2 redémarrages hors démarrage initial"
        ),
    }


def causes(recs: dict[str, dict]) -> Counter:
    return Counter(r.get("cause_a1") or "non mesuré" for r in recs.values())


def durations(recs: dict[str, dict]) -> dict:
    t = [r["duree_tache_s"] for r in recs.values() if r.get("duree_tache_s")]
    a1 = [r["a1"]["duree_totale_s"] for r in recs.values() if r.get("a1", {}).get("duree_totale_s")]

    def med(x: list[float]) -> float | str:
        return round(statistics.median(x), 1) if x else "non mesuré"

    return {"taches": len(t), "mediane_tache_s": med(t), "mediane_a1_s": med(a1),
            "total_h": round(sum(t) / 3600, 2)}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    config = args[0] if args else "secours,fenetres"
    recs = load(config)
    log_text = LOG.read_text(encoding="utf-8") if LOG.exists() else ""
    out = {
        "configuration": config,
        "taches": len(recs),
        "environnement_invalide": sorted(i for i, r in recs.items() if r.get("env_invalide")),
        "machine": machine(recs),
        "durees": durations(recs),
        "premiere_cause_a1": dict(causes(recs)),
        "llama_server": restarts(log_text, since="=== NUIT"),
        "incidents": incidents(log_text, since="=== NUIT"),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
