"""Nettoyage du disque : supprime les images Podman des tâches d'un ensemble (par défaut dev_easy).

Seules les images des tâches de l'ensemble sont visées ; une image absente est ignorée. Un seul
consommateur Podman à la fois : ne pas lancer pendant une passe.

Usage : python -m scripts.nettoyer_images [dev_easy]
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def supprimer(cl, images: list[str]) -> tuple[int, list[str]]:
    """Supprime les images présentes ; renvoie (nombre supprimées, échecs)."""
    faites, echecs = 0, []
    for image in images:
        try:
            cl.images.get(image)
        except Exception:
            continue
        try:
            cl.images.remove(image, force=True)
            faites += 1
        except Exception as exc:
            echecs.append(f"{image} : {str(exc)[:120]}")
    return faites, echecs


def main() -> int:
    from eval.e4_night import client, image_of
    from eval.swe_harness import load_task

    nom = sys.argv[1] if len(sys.argv) > 1 else "dev_easy"
    if nom != "dev_easy":
        print("REFUS : seul le nettoyage de dev_easy est prévu.")
        return 2
    ids = (ROOT / "eval" / "sets" / f"{nom}.txt").read_text(encoding="utf-8").split()
    avant = shutil.disk_usage(ROOT.anchor).free / 1e9
    faites, echecs = supprimer(client(), [image_of(load_task(i)) for i in ids])
    apres = shutil.disk_usage(ROOT.anchor).free / 1e9
    print(f"{faites} images {nom} supprimées ; disque libre {avant:.0f} -> {apres:.0f} Go")
    for ligne in echecs:
        print("  échec :", ligne)
    return 0


if __name__ == "__main__":
    sys.exit(main())
