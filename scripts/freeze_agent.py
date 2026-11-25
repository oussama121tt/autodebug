"""Gel des prompts et de l'agent : manifeste, commit, tag Git ``gel-agent`` (créé ET poussé).

Lancé dès que la configuration est choisie (``eval/results/choix_configuration.json``). Après le
gel, plus aucune modification de ``src/autodebug/`` ni de ``prompts/``, sauf bug d'infrastructure
documenté (jamais un réglage) : une telle exception met à jour le manifeste et ajoute une entrée
``exceptions`` avec la raison écrite ; ``tests/test_gel_agent.py`` échoue sinon.

Le manifeste ``docs/gel_agent.json`` contient la configuration, les SHA-256 des fichiers de
``prompts/`` et de ``src/autodebug/``. Le tag annoté porte la configuration et les hash des prompts.

Usage : python -m scripts.freeze_agent
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "gel_agent.json"
CHOIX = ROOT / "eval" / "results" / "choix_configuration.json"
TAG = "gel-agent"
BRANCH = "f-agent"
GELES = ("prompts", "src/autodebug")
CO_AUTEUR = "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hashes(root: Path = ROOT) -> dict[str, dict[str, str]]:
    """SHA-256 de chaque fichier gelé (``__pycache__`` ignoré), chemins POSIX relatifs."""
    out: dict[str, dict[str, str]] = {}
    for rel in GELES:
        files = sorted(
            p
            for p in (root / rel).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
        )
        out[rel] = {p.relative_to(root).as_posix(): sha256(p) for p in files}
    return out


def build_manifest(config: str, critere: str, root: Path = ROOT) -> dict:
    h = hashes(root)
    return {
        "gel": TAG,
        "date": dt.datetime.now().isoformat(timespec="seconds"),
        "configuration": config,
        "critere_decisif": critere,
        "prompts": h["prompts"],
        "src_autodebug": h["src/autodebug"],
        "exceptions": [],
        "regle": (
            "Plus aucune modification de src/autodebug/ ni de prompts/, sauf bug "
            "d'infrastructure documenté (champ exceptions) ; jamais un réglage."
        ),
    }


def verifier(manifest: dict, root: Path = ROOT) -> list[str]:
    """Fichiers gelés modifiés, ajoutés ou supprimés depuis le gel (liste vide = intact)."""
    now = hashes(root)
    ecarts: list[str] = []
    for cle, groupe in (("prompts", "prompts"), ("src_autodebug", "src/autodebug")):
        ref, cur = manifest[cle], now[groupe]
        ecarts += [f"modifié : {f}" for f in ref if f in cur and cur[f] != ref[f]]
        ecarts += [f"supprimé : {f}" for f in ref if f not in cur]
        ecarts += [f"ajouté : {f}" for f in cur if f not in ref]
    return ecarts


def git(*args: str) -> str:
    res = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} : {res.stderr.strip()[:300]}")
    return res.stdout.strip()


def main() -> int:
    if git("branch", "--show-current") != BRANCH:
        print(f"REFUS : la branche courante n'est pas {BRANCH}.")
        return 2
    if git("tag", "--list", TAG):
        print(f"REFUS : le tag {TAG} existe déjà (le gel ne se refait pas).")
        return 2
    sale = git("status", "--porcelain", "--", *GELES)
    if sale:
        print("REFUS : fichiers gelés non commités :\n" + sale)
        return 2
    choix = json.loads(CHOIX.read_text(encoding="utf-8"))
    manifest = build_manifest(choix["configuration_choisie"], choix["critere_decisif"])
    MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    git(
        "add",
        "docs/gel_agent.json",
        "eval/results/choix_configuration.json",
        "eval/results/choix_configuration.md",
    )
    message = "\n".join(
        [
            f"GEL de l'agent et des prompts : configuration {manifest['configuration']}",
            "",
            "Plus aucune modification de src/autodebug/ ni de prompts/ (sauf bug d'infrastructure",
            "documenté). Manifeste : docs/gel_agent.json.",
            "",
            CO_AUTEUR,
        ]
    )
    git("commit", "-m", message)
    lignes = "\n".join(f"{sha}  {f}" for f, sha in manifest["prompts"].items())
    titre = f"gel-agent : configuration F3 = {manifest['configuration']}"
    git("tag", "-a", TAG, "-m", f"{titre}\n\nSHA-256 des prompts :\n{lignes}")
    git("push", "origin", BRANCH, TAG)
    print(f"gel effectué : tag {TAG} créé et poussé, configuration {manifest['configuration']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
