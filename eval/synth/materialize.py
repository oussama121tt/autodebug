"""N1 : régénère eval/synth/cases/ à partir de repos.json (commits figés) et des mutants acceptés
du journal eval/synth/build_log.jsonl, puis vérifie le résultat.

Le journal ne garde ni l'issue ni le patch : chaque site accepté est donc ré-évalué sur un clone
propre (même critères (a), (b), (c) et même génération d'issue que le constructeur). Les cas sont
écrits dans l'ordre du journal, avec les mêmes identifiants (``<dépôt>-NNN``).

Contrôles, dans l'ordre :
1. chaque site accepté du journal est re-accepté, et produit l'identifiant de cas journalisé ;
2. la liste des identifiants a le SHA-256 de eval/sets/synth60.txt (bd55ec0b…231e) et est identique
   au fichier ;
3. chaque cas reproduit les échecs de son meta.json (eval.synth.verify_cases.verify).

Usage : uv run python -m eval.synth.materialize [bibliothèque]   (défaut : boltons)
Ne réécrit jamais eval/sets/synth60.txt.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

from eval.synth import build_synth60 as b
from eval.synth.mutate import enumerate_sites, evaluate_site_reason, write_case
from eval.synth.verify_cases import verify

SYNTH60_SHA256 = "bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e"


class MaterializeError(RuntimeError):
    """Une étape de régénération ou de vérification ne passe pas."""


def accepted_rows(library: str, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Mutants acceptés du journal pour une bibliothèque, dans l'ordre du journal, sans doublon."""
    if rows is None:
        _, rows = b._read_log()
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in rows:
        if not (r.get("accepted") and r.get("library") == library and r.get("case")):
            continue
        if r["key"] in seen:
            raise MaterializeError(f"clé de site dupliquée parmi les acceptés : {r['key']}")
        seen.add(r["key"])
        out.append(r)
    return out


def expected_names(rows: list[dict[str, Any]]) -> list[str]:
    return [r["case"] for r in rows]


def checkout_config() -> dict[str, Any]:
    """Réglages de checkout communs aux dépôts (repos.json, champ ``checkout``)."""
    return json.loads(b.REPOS_JSON.read_text(encoding="utf-8"))["checkout"]


def _retry_writable(func, path, _exc) -> None:
    """Windows : les objets Git sont en lecture seule ; on lève l'attribut puis on réessaie."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def ensure_clone(library: str, commit: str) -> Path:
    """Clone propre au commit figé (data/synth/repos/<dépôt>), créé si absent.

    Le réglage ``core.autocrlf`` vient de repos.json (``checkout.autocrlf``), pas de la config
    globale de la machine. Un clone dont le réglage diffère est recréé.
    """
    repo_meta = next(d for d in b._load_repos() if d["nom"] == library)
    autocrlf = "true" if checkout_config()["autocrlf"] else "false"
    clone = b.CLONES / library
    if (clone / ".git").exists():
        local = subprocess.run(
            ["git", "config", "--local", "--get", "core.autocrlf"],
            cwd=clone,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if local != autocrlf:
            shutil.rmtree(clone, onerror=_retry_writable)
    if not (clone / ".git").exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "-c", f"core.autocrlf={autocrlf}", "clone", repo_meta["source"], str(clone)],
            check=True,
        )
        subprocess.run(
            ["git", "config", "--local", "core.autocrlf", autocrlf], cwd=clone, check=True
        )
    subprocess.run(
        ["git", "-c", f"core.autocrlf={autocrlf}", "checkout", "-q", "-f", commit],
        cwd=clone,
        check=True,
    )
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=clone, capture_output=True, text=True, check=True
    ).stdout.strip()
    if head != commit:
        raise MaterializeError(f"{library} : HEAD {head} au lieu du commit figé {commit}")
    return clone


def ensure_venv(library: str, clone: Path) -> Path:
    """venv local (data/synth/venv-<dépôt>) : pytest + le dépôt installé en éditable, si absent."""
    venv_dir = b.VENVS / f"venv-{library}"
    python = venv_dir / "Scripts" / "python.exe"
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
        subprocess.run(
            [str(python), "-m", "pip", "install", "--quiet", "pytest", "-e", str(clone)],
            check=True,
        )
    return python


def find_site(library: str, clone: Path, row: dict[str, Any]) -> tuple[Any, str]:
    """Retrouve le Site journalisé dans le fichier source propre (même clé que le constructeur)."""
    source = (clone / row["file"]).read_text(encoding="utf-8")
    for site in enumerate_sites(row["file"], source):
        if b._site_key(library, site) == row["key"]:
            return site, source
    raise MaterializeError(f"site introuvable à la régénération : {row['key']}")


def regenerate(library: str, rows: list[dict[str, Any]], clone: Path, python: Path) -> list[str]:
    """Reconstruit eval/synth/cases/<dépôt>-* ; renvoie les identifiants écrits, dans l'ordre."""
    commit = next(d["commit"] for d in b._load_repos() if d["nom"] == library)
    for old in b.CASES.glob(f"{library}-*"):
        shutil.rmtree(old)
    names: list[str] = []
    for index, row in enumerate(rows, start=1):
        site, source = find_site(library, clone, row)
        mutant, motif = evaluate_site_reason(clone, library, commit, python, site, source)
        if mutant is None:
            raise MaterializeError(f"{row['case']} : rejeté à la régénération ({motif})")
        originals = {
            rel: (clone / rel).read_text(encoding="utf-8")
            for rel in {f["fichier"] for f in mutant.failing}
        }
        case = write_case(b.CASES, mutant, originals, index)
        if case.name != row["case"]:
            raise MaterializeError(f"identifiant {case.name} au lieu de {row['case']}")
        names.append(case.name)
    return names


def check_set(names: list[str]) -> str:
    """Vérifie la liste contre eval/sets/synth60.txt (hash et contenu). Renvoie le SHA-256."""
    body = ("\n".join(sorted(names)) + "\n").encode("utf-8")
    digest = hashlib.sha256(body).hexdigest()
    if digest != SYNTH60_SHA256:
        raise MaterializeError(f"liste régénérée : SHA-256 {digest} au lieu de {SYNTH60_SHA256}")
    fichier = b.SET_FILE.read_bytes()
    if fichier != body:
        raise MaterializeError(f"{b.SET_FILE} ne correspond pas à la liste régénérée")
    return digest


def verify_all(library: str, names: list[str]) -> list[dict[str, Any]]:
    return [verify(name, library) for name in names]


def main(argv: list[str] | None = None) -> int:
    library = (argv or sys.argv[1:] or ["boltons"])[0]
    rows = accepted_rows(library)
    if not rows:
        print(f"aucun mutant accepté pour {library} dans le journal", flush=True)
        return 1
    commit = next(d["commit"] for d in b._load_repos() if d["nom"] == library)
    clone = ensure_clone(library, commit)
    python = ensure_venv(library, clone)
    names = regenerate(library, rows, clone, python)
    digest = check_set(names)
    print(f"liste : {len(names)} cas, SHA-256 {digest} = synth60.txt", flush=True)
    results = verify_all(library, names)
    for r in results:
        print(json.dumps(r, ensure_ascii=False), flush=True)
    ok = sum(r["verdict"] == "OK" for r in results)
    print(f"{library} : {ok}/{len(results)} cas valides (meta.json)", flush=True)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MaterializeError as exc:
        print(f"ERREUR : {exc}", flush=True)
        sys.exit(1)
