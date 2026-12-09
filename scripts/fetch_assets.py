"""Télécharge les actifs externes épinglés dans assets.lock (binaire llama.cpp, GGUF).

Pour chaque actif : version épinglée (révision Hugging Face ou build GitHub), taille annoncée
avant le téléchargement, SHA-256 vérifié après. Un fichier dont le hash diffère est supprimé et
le script s'arrête. Téléchargement avec curl.exe (reprise possible), jamais Invoke-WebRequest.

Groupes : n1 (binaire llama.cpp + runtime CUDA, GGUF 2B), n2 (9B, 35B-A3B), embed (embedding),
juge (gpt-oss-20b),
ft (poids Qwen3.5-2B et sources llama.cpp pour T3').
Par défaut : n1 seulement.

Usage :
  uv run python -m scripts.fetch_assets                    # annonce, puis demande confirmation
  uv run python -m scripts.fetch_assets --dry-run          # annonce seulement
  uv run python -m scripts.fetch_assets --groupe n2 --yes  # téléchargement sans question
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

from autodebug.config import DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "assets.lock"
# Les destinations du lock sont relatives à AUTODEBUG_DATA_DIR (hors OneDrive).
GROUPES = ("n1", "n2", "embed", "juge", "ft")
CHUNK = 1024 * 1024


class AssetError(RuntimeError):
    """Actif introuvable, mal formé, ou hash non conforme."""


def load_lock(path: Path = LOCK) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    actifs = data["actifs"]
    for a in actifs:
        for champ in ("nom", "groupe", "fichier", "taille", "sha256", "destination"):
            if champ not in a:
                raise AssetError(f"assets.lock : champ « {champ} » absent pour {a.get('nom')}")
        if len(a["sha256"]) != 64:
            raise AssetError(f"assets.lock : SHA-256 mal formé pour {a['nom']}")
    return actifs


def url_of(actif: dict[str, Any]) -> str:
    if "source" in actif:
        return actif["source"]
    return f"https://huggingface.co/{actif['depot']}/resolve/{actif['revision']}/{actif['fichier']}"


def select(actifs: list[dict[str, Any]], groupe: str) -> list[dict[str, Any]]:
    if groupe == "all":
        return list(actifs)
    if groupe not in GROUPES:
        raise AssetError(f"groupe inconnu : {groupe} (attendu : {', '.join(GROUPES)}, all)")
    return [a for a in actifs if a["groupe"] == groupe]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def cible(actif: dict[str, Any], root: Path = DATA_DIR) -> Path:
    return root / actif["destination"] / actif["fichier"]


def etat(actif: dict[str, Any], root: Path = DATA_DIR) -> str:
    path = cible(actif, root)
    if not path.exists():
        return "à télécharger"
    if path.stat().st_size != actif["taille"]:
        return "incomplet"
    return "présent, hash OK" if sha256_file(path) == actif["sha256"] else "présent, HASH DIFFÉRENT"


def annonce(actifs: list[dict[str, Any]], root: Path = DATA_DIR) -> int:
    """Affiche le plan et renvoie la taille restant à télécharger (octets)."""
    total = 0
    print(f"{'nom':<32} {'groupe':<6} {'taille':>10}  {'état':<22} destination")
    for a in actifs:
        etat_a = etat(a, root)
        if etat_a == "à télécharger" or etat_a == "incomplet":
            total += a["taille"]
        go = a["taille"] / 1024**3
        print(f"{a['nom']:<32} {a['groupe']:<6} {go:>8.2f} Go  {etat_a:<22} {a['destination']}")
    print(f"À télécharger : {total / 1024**3:.2f} Go")
    return total


def telecharge(actif: dict[str, Any], root: Path = DATA_DIR, limite: str | None = None) -> None:
    """curl.exe avec reprise ; vérifie la taille puis le SHA-256 ; rien n'est gardé si ça échoue."""
    path = cible(actif, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    url = url_of(actif)
    print(f"-> {actif['nom']} : {url}", flush=True)
    subprocess.run(
        [
            "curl.exe",
            "-L",
            "--fail",
            "--retry",
            "3",
            *(["--limit-rate", limite] if limite else []),
            "-C",
            "-",
            "--output",
            str(part),
            url,
        ],
        check=True,
    )
    taille = part.stat().st_size
    if taille != actif["taille"]:
        part.unlink()
        raise AssetError(
            f"{actif['nom']} : taille {taille} au lieu de {actif['taille']} (supprimé)"
        )
    digest = sha256_file(part)
    if digest != actif["sha256"]:
        part.unlink()
        raise AssetError(
            f"{actif['nom']} : SHA-256 {digest} au lieu de {actif['sha256']} (supprimé)"
        )
    part.replace(path)
    print(f"   sha256 OK : {digest}", flush=True)
    if actif.get("extraire"):
        extrait(path, path.parent)


def extrait(archive: Path, dest: Path) -> None:
    """Décompresse un zip ; refuse les chemins qui sortent du dossier de destination."""
    racine = dest.resolve()
    with zipfile.ZipFile(archive) as zf:
        for membre in zf.namelist():
            cible_membre = (dest / membre).resolve()
            if racine not in (cible_membre, *cible_membre.parents):
                raise AssetError(f"archive suspecte : chemin hors destination ({membre})")
        zf.extractall(dest)
    print(f"   extrait dans {dest}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--groupe", default="n1", choices=[*GROUPES, "all"])
    parser.add_argument("--dry-run", action="store_true", help="annonce seulement")
    parser.add_argument("--yes", action="store_true", help="pas de confirmation")
    parser.add_argument("--limite-debit", help="débit maximal de curl, ex. 300k")
    args = parser.parse_args(argv)

    try:
        actifs = select(load_lock(), args.groupe)
        restant = annonce(actifs)
        if args.dry_run or restant == 0:
            return 0
        if not args.yes:
            if not sys.stdin.isatty():
                print("confirmation impossible sans terminal : relancer avec --yes", flush=True)
                return 2
            reponse = input(f"Télécharger {restant / 1024**3:.2f} Go ? [o/N] ").strip().lower()
            if reponse not in ("o", "oui", "y", "yes"):
                print("annulé", flush=True)
                return 1
        for a in actifs:
            if etat(a) == "présent, hash OK":
                print(f"= {a['nom']} déjà présent", flush=True)
                continue
            telecharge(a, limite=args.limite_debit)
    except (AssetError, subprocess.CalledProcessError) as exc:
        print(f"ERREUR : {exc}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
