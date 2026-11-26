"""Précharge les images Podman des tâches restantes de T3' pendant la génération.

    python -u -m scripts.prefetch_t3

Un seul ``podman pull`` à la fois, dans l'ordre de passage, jamais la tâche en cours. Ne supprime
rien et ne change pas l'ordre. Disque de l'hôte sous 155 Go ou RAM libre sous 1 Go : le pull en
cours est interrompu ; reprise seulement au-dessus de 155 Go et de 3 Go de RAM. S'arrête avec la
génération.
"""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import time

from eval import t3_eval
from eval.e4_night import free_ram_mb
from eval.swe_harness import load_task

DISQUE_MIN_GO = 155.0
RAM_MIN_MO = 1024
RAM_REPRISE_MO = 3072
JOURNAL_GEN = t3_eval.ROOT / "data" / "e4" / "t3_gen.log"


def noter(texte: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {texte}", flush=True)


def disque_go() -> float:
    return shutil.disk_usage(t3_eval.ROOT.anchor).free / 1e9


def alerte() -> str | None:
    if disque_go() < DISQUE_MIN_GO:
        return f"disque libre {disque_go():.1f} Go < {DISQUE_MIN_GO} Go"
    if free_ram_mb() < RAM_MIN_MO:
        return f"RAM libre {free_ram_mb()} Mo < {RAM_MIN_MO} Mo"
    return None


def restantes(taches: list[str]) -> list[str]:
    faites = set(t3_eval.lire_jsonl(t3_eval.DATA / "9b" / "generations.jsonl"))
    return [t for t in taches if t not in faites]


def presente(ref: str) -> bool:
    return subprocess.run(["podman", "image", "exists", ref], check=False).returncode == 0


def fini() -> bool:
    return "passe 1 terminée" in JOURNAL_GEN.read_text(encoding="utf-8", errors="replace")


def main() -> None:
    taches = t3_eval.taches_dev_easy()
    refs = {t: f"docker.io/{load_task(t)['docker_image']}:latest" for t in restantes(taches)}
    en_attente = False
    while not fini():
        reste = restantes(taches)
        if len(reste) < 2:
            break
        motif = alerte()
        if motif or (en_attente and free_ram_mb() < RAM_REPRISE_MO):
            if not en_attente:
                noter(f"SUSPENDU : {motif}")
                en_attente = True
            time.sleep(30)
            continue
        if en_attente:
            noter("reprise")
            en_attente = False
        cible = next((t for t in reste[1:] if not presente(refs[t])), None)
        if cible is None:
            time.sleep(60)
            continue
        t0 = time.perf_counter()
        noter(f"pull {cible}")
        p = subprocess.Popen(
            ["podman", "pull", refs[cible]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        while p.poll() is None:
            motif = alerte()
            if motif:
                p.kill()
                p.wait()
                noter(f"SUSPENDU pendant {cible} : {motif}")
                en_attente = True
                break
            time.sleep(10)
        else:
            etat = "ok" if p.returncode == 0 else f"échec rc {p.returncode}"
            noter(f"{cible} : {etat} en {time.perf_counter() - t0:.0f} s ; {disque_go():.1f} Go")
            if p.returncode:
                time.sleep(60)
    noter("fin du préchargement")


if __name__ == "__main__":
    main()
