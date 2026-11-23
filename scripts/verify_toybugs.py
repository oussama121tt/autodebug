"""Vérifie les bugs jouets : tests verts, test caché rouge puis vert, patch applicable.

Pour chaque dossier ``tests/fixtures/toybugs/<nom>/`` :

1. les tests existants de ``repo/`` passent sur le code bogué ;
2. le test caché (``oracle/test_hidden.py``) échoue sur le code bogué, par une assertion ou une
   exception du code (pas une erreur d'import ou de collecte) ;
3. ``oracle/patch.diff`` (ou ``oracle/reference.patch`` pour les trois jouets historiques)
   s'applique proprement avec ``git apply`` ;
4. le test caché passe après le patch ;
5. la suite complète de ``repo/tests`` passe après le patch ;
6. pour les jouets au format v3 (``issue.md``), l'issue ne contient ni le nom d'une fonction
   modifiée ni le nom d'un fichier modifié.

Les trois jouets historiques (``issue.txt`` + ``reference.patch``) ne sont pas soumis au
contrôle 6 : leur consigne était d'ajouter seulement ``test_hidden.py`` et ``meta.json``.

Usage :
    python -m scripts.verify_toybugs
    python -m scripts.verify_toybugs --toy bug_borne_preview
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

TOYS_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "toybugs"
META_KEYS = {"famille", "difficulte", "titre"}
RE_HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@")
RE_DEF = re.compile(r"^(\s*)(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(")


def mentions(text: str, term: str) -> bool:
    return re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE) is not None


@dataclass
class Result:
    name: str
    famille: str = ""
    difficulte: str = ""
    errors: list[str] = field(default_factory=list)
    legacy: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors


def run_pytest(cwd: Path, target: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", target],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def leak_terms(patch_text: str, repo: Path) -> tuple[set[str], set[str]]:
    """Noms de fonctions englobant les lignes modifiées et fichiers modifiés.

    Les noms sont lus dans le fichier *bogué* (``repo/``) : une ligne de contexte ou une ligne
    supprimée du diff existe dans ce fichier. On remonte ensuite jusqu'au ``def`` de portée
    supérieure.
    """
    symbols: set[str] = set()
    files: set[str] = set()
    current: Path | None = None
    old_line = 0
    for line in patch_text.splitlines():
        if line.startswith("--- a/"):
            rel = line[len("--- a/") :]
            current = repo / rel
            files.add(Path(rel).name)
            files.add(Path(rel).stem)
        elif line.startswith("@@"):
            match = RE_HUNK.match(line)
            old_line = int(match.group(1)) if match else 0
        elif current is not None and old_line:
            if line.startswith("+"):
                continue
            if line.startswith(("-", " ")):
                if current.exists():
                    source = current.read_text(encoding="utf-8").splitlines()
                    index = old_line - 1
                    if 0 <= index < len(source):
                        indent = len(source[index]) - len(source[index].lstrip())
                        found = False
                        for previous in range(index, -1, -1):
                            match = RE_DEF.match(source[previous])
                            if match and len(match.group(1)) <= indent:
                                symbols.add(match.group(2))
                                found = True
                                break
                        if not found and indent == 0:
                            # ligne de module modifiée : toutes les fonctions sont candidates
                            symbols.update(
                                match.group(2)
                                for line_text in source
                                if (match := RE_DEF.match(line_text))
                            )
                if line.startswith("-"):
                    old_line += 1
                else:
                    old_line += 1
    return symbols, files


def check_meta(toy: Path, result: Result) -> None:
    path = toy / "meta.json"
    if not path.exists():
        result.errors.append("meta.json absent")
        return
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result.errors.append(f"meta.json illisible : {exc}")
        return
    missing = META_KEYS - meta.keys()
    if missing:
        result.errors.append(f"meta.json : clés manquantes {sorted(missing)}")
    if meta.get("difficulte") not in ("simple", "difficile"):
        result.errors.append(f"meta.json : difficulté invalide {meta.get('difficulte')!r}")
    result.famille = str(meta.get("famille", ""))
    result.difficulte = str(meta.get("difficulte", ""))


def check_toy(toy: Path) -> Result:
    result = Result(name=toy.name)
    check_meta(toy, result)
    repo = toy / "repo"
    if not repo.is_dir():
        result.errors.append("repo/ absent")
        return result

    issue_md = toy / "issue.md"
    issue_txt = toy / "issue.txt"
    result.legacy = issue_md.exists() is False and issue_txt.exists()
    if not issue_md.exists() and not issue_txt.exists():
        result.errors.append("issue.md (ou issue.txt) absent")

    hidden_src = toy / "oracle" / "test_hidden.py"
    if not hidden_src.exists():
        result.errors.append("oracle/test_hidden.py absent")
        return result
    patch_src = toy / "oracle" / "patch.diff"
    if not patch_src.exists():
        patch_src = toy / "oracle" / "reference.patch"
    if not patch_src.exists():
        result.errors.append("oracle/patch.diff absent")
        return result

    if issue_md.exists():
        symbols, files = leak_terms(patch_src.read_text(encoding="utf-8"), repo)
        issue = issue_md.read_text(encoding="utf-8")
        for symbol in sorted(symbols):
            if mentions(issue, symbol):
                result.errors.append(f"fuite dans issue.md : fonction {symbol!r}")
        for name in sorted(files):
            if name and mentions(issue, name):
                result.errors.append(f"fuite dans issue.md : fichier {name!r}")

    with tempfile.TemporaryDirectory(prefix=f"verify_{toy.name}_") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(repo, work)

        existing = run_pytest(work, "tests")
        if existing.returncode != 0:
            result.errors.append(f"tests existants rouges avant patch :\n{tail(existing.stdout)}")
            return result

        hidden = work / "tests" / "test_hidden.py"
        hidden.write_text(hidden_src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        red = run_pytest(work, "tests/test_hidden.py")
        if red.returncode == 0:
            result.errors.append("test caché vert sur le code bogué")
        elif red.returncode != 1:
            result.errors.append(
                f"test caché : erreur de collecte ou d'exécution (rc={red.returncode})"
            )
        for marker in ("ImportError", "ModuleNotFoundError", "SyntaxError", "NameError"):
            if marker in red.stdout:
                result.errors.append(f"test caché rouge par {marker}, pas par une assertion")
                break

        apply_check = subprocess.run(
            ["git", "apply", "--check", str(patch_src)],
            cwd=work,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if apply_check.returncode != 0:
            result.errors.append(f"patch non applicable :\n{apply_check.stderr.strip()}")
            return result
        subprocess.run(
            ["git", "apply", str(patch_src)],
            cwd=work,
            check=True,
            capture_output=True,
        )

        green = run_pytest(work, "tests/test_hidden.py")
        if green.returncode != 0:
            result.errors.append(f"test caché rouge après patch :\n{tail(green.stdout)}")
        full = run_pytest(work, "tests")
        if full.returncode != 0:
            result.errors.append(f"suite complète rouge après patch :\n{tail(full.stdout)}")
    return result


def tail(text: str, limit: int = 1200) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(lines[-12:])[:limit]


def main() -> int:
    parser = argparse.ArgumentParser(description="Vérifie les bugs jouets.")
    parser.add_argument("--toy", action="append", help="nom d'un jouet à vérifier (répétable)")
    args = parser.parse_args()

    if not TOYS_DIR.is_dir():
        print(f"Dossier introuvable : {TOYS_DIR}", file=sys.stderr)
        return 2
    toys = sorted(path for path in TOYS_DIR.iterdir() if path.is_dir())
    if args.toy:
        wanted = set(args.toy)
        toys = [toy for toy in toys if toy.name in wanted]
        missing = wanted - {toy.name for toy in toys}
        if missing:
            print(f"Jouets inconnus : {sorted(missing)}", file=sys.stderr)
            return 2

    results = [check_toy(toy) for toy in toys]
    for result in results:
        label = f"{result.famille}/{result.difficulte}" if result.famille else "?"
        suffix = "  (historique : issue.txt)" if result.legacy else ""
        print(f"{'OK  ' if result.ok else 'ÉCHEC'} {result.name:<28} {label}{suffix}")
        for error in result.errors:
            print(f"      - {error}")

    failed = [result for result in results if not result.ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} jouets vérifiés")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
