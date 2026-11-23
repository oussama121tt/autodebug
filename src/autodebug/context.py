"""Contexte donné au LLM (F3) : fonctions pures, testables sans LLM ni conteneur.

Aucune de ces fonctions n'utilise la solution : elles ne lisent que le dépôt et le texte de l'issue.

- ``import_path`` : chemin d'import réel d'un fichier du dépôt (``from pkg.mod import f``) ;
- ``reproduction_context`` : ajoute au contexte de reproduction les chemins d'import réels des
  symboles candidats et 1 ou 2 tests existants du module ;
- ``patch_source`` : extraits du fichier fautif (fenêtres autour des fonctions localisées) au lieu
  de ses 400 premières lignes ;
- ``issue_static_ranking`` : signal « statique » de la liste de secours (pile et identifiants cités
  dans l'issue), utilisé quand la reproduction échoue et que la SBFL ne peut pas tourner.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

PATCH_WHOLE_FILE_LINES = (
    400  # jusqu'à cette taille, le fichier est donné en entier (comportement d'origine)
)
WINDOW_MARGIN = 6  # lignes de contexte autour d'une fonction
WINDOW_MAX_LINES = 160  # une fonction plus longue est coupée autour de la ligne fautive
HEADER_MAX_LINES = 25  # début de fichier (imports) ajouté aux fenêtres
TEST_EXCERPT_LINES = 40
SRC_ROOTS = ("src", "lib")

_ISSUE_FRAME = re.compile(r'File "(?P<file>[^"]+\.py)", line (?P<line>\d+)')
_CALL_NAME = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\s*\(")
_BACKTICK = re.compile(r"`([A-Za-z_][A-Za-z0-9_.]{2,})(?:\(\))?`")


def import_path(rel_file: str, repo: Path) -> str:
    """Chemin d'import d'un fichier : ``pkg/pagination.py`` -> ``pkg.pagination``.

    Remonte les dossiers qui contiennent un ``__init__.py`` ; sans paquet, retire un éventuel
    dossier ``src`` / ``lib`` de tête.
    """
    parts = list(Path(rel_file).with_suffix("").parts)
    if not parts:
        return ""
    last = len(parts) - 1
    j = last - 1
    while j >= 0 and (Path(repo) / Path(*parts[: j + 1]) / "__init__.py").is_file():
        j -= 1
    module = parts[j + 1 :]
    if j == last - 1 and last > 0:  # aucun dossier-paquet : disposition à plat ou « src »
        module = parts[1:] if parts[0] in SRC_ROOTS else parts
    if module and module[-1] == "__init__":
        module = module[:-1]
    return ".".join(module)


def _qualname(symbol_id: str) -> str:
    return symbol_id.split("::", 1)[-1]


def import_lines(symbols: Iterable[Any], repo: Path, limit: int = 3) -> list[str]:
    """Lignes ``from <module> import <nom>`` pour les premiers symboles (fonction ou classe)."""
    lines: list[str] = []
    for sym in symbols:
        top = _qualname(sym.id).split(".")[0]  # une méthode s'importe par sa classe
        line = f"from {import_path(sym.file, repo)} import {top}"
        if line not in lines:
            lines.append(line)
        if len(lines) >= limit:
            break
    return lines


def reproduction_context(
    base_context: str,
    symbols: list[Any],
    repo: Path,
    test_files: list[str],
    *,
    max_tests: int = 2,
) -> str:
    """Contexte de reproduction : extraits de code (existants) + imports réels + tests du module."""
    parts = [base_context] if base_context else []
    imports = import_lines(symbols, repo)
    if imports:
        parts.append(
            "# Chemin d'import réel (à utiliser tel quel dans le test)\n" + "\n".join(imports)
        )
    for rel in test_files[:max_tests]:
        path = Path(repo) / rel
        if not path.is_file():
            continue
        text = "\n".join(
            path.read_text(encoding="utf-8", errors="replace").splitlines()[:TEST_EXCERPT_LINES]
        )
        parts.append(f"# Test existant du module : {rel} (début du fichier)\n{text}")
    return "\n\n".join(parts)


# ---------- contexte du patch ----------


def _merge(windows: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for a, b in sorted(windows):
        if merged and a <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def patch_windows(
    n_lines: int, spans: list[tuple[int, int]], focus_line: int | None, first_def: int | None
) -> list[tuple[int, int]]:
    """Fenêtres (lignes 1-indexées, bornes incluses) autour des fonctions localisées."""
    wins: list[tuple[int, int]] = []
    if first_def and first_def > 1:  # imports et constantes de tête
        wins.append((1, min(first_def - 1, HEADER_MAX_LINES)))
    for a, b in spans:
        a, b = max(1, a - WINDOW_MARGIN), min(n_lines, b + WINDOW_MARGIN)
        if b - a + 1 > WINDOW_MAX_LINES:  # fonction très longue : autour de la ligne fautive
            center = focus_line if focus_line and a <= focus_line <= b else (a + b) // 2
            a = max(a, center - WINDOW_MAX_LINES // 2)
            b = min(b, a + WINDOW_MAX_LINES - 1)
        wins.append((a, b))
    return _merge(wins)


def patch_source(
    text: str,
    spans: list[tuple[int, int]],
    focus_line: int | None = None,
    first_def: int | None = None,
    *,
    whole_file_lines: int = PATCH_WHOLE_FILE_LINES,
) -> str:
    """Source donnée au LLM pour le patch.

    Fichier court : en entier (comme avant). Fichier long : fenêtres autour des fonctions
    localisées, chacune précédée d'une ligne ``# lignes a-b`` (jamais à recopier dans SEARCH).
    Sans fonction localisée : les premières lignes, comme avant.
    """
    lines = text.splitlines()
    if len(lines) <= whole_file_lines or not spans:
        return "\n".join(lines[:whole_file_lines])
    wins = patch_windows(len(lines), spans, focus_line, first_def)
    out: list[str] = []
    for a, b in wins:
        out.append(f"# lignes {a}-{b}")
        out.append("\n".join(lines[a - 1 : b]))
    return "\n".join(out)


# ---------- liste de secours (reproduction échouée) ----------


def issue_static_ranking(index: Any, issue_text: str) -> list[str]:
    """Symboles désignés par l'issue elle-même, sans rien exécuter.

    1. cadres d'une pile d'appels collée dans l'issue (du plus interne au plus externe) ;
    2. identifiants cités entre accents graves ou appelés (``nom(``) qui ont une définition unique
       ou peu nombreuse dans le dépôt, dans l'ordre d'apparition.
    """
    seen: list[str] = []

    def add(sym: Any) -> None:
        if sym is not None and sym.kind != "module" and not sym.is_test and sym.id not in seen:
            seen.append(sym.id)

    frames = [
        (m["file"].replace("\\", "/"), int(m["line"])) for m in _ISSUE_FRAME.finditer(issue_text)
    ]
    for file, line in reversed(frames):
        rel = next(
            (
                f
                for f in index._by_file
                if f == file or file.endswith("/" + f) or f.endswith("/" + file)
            ),
            None,
        )
        if rel:
            add(index.symbol_at(rel, line))
    names = [m.group(1).split(".")[-1] for m in _BACKTICK.finditer(issue_text)]
    names += [m.group(1) for m in _CALL_NAME.finditer(issue_text)]
    for name in dict.fromkeys(names):
        defs = [s for s in index.find_definition(name) if s.kind != "module" and not s.is_test]
        if 0 < len(defs) <= 3:
            for sym in defs:
                add(sym)
    return seen
