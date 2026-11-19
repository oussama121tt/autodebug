"""Localisation : fusion RRF de trois classements.

1. BM25 sur le texte de l'issue (index v4, tests exclus) ;
2. cadres de la pile d'appel du test qui échoue (fichier:ligne, du plus interne au plus externe) ;
3. SBFL Ochiai : couverture par test (coverage.py, dynamic_context = test_function).

Ochiai (par fonction) : ef / sqrt(nf * (ef + ep)), où ef/ep = nombre de tests qui échouent/passent
et couvrent la fonction, nf = nombre total de tests qui échouent.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

from autodebug.indexer import RepoIndex

RRF_K = 60
FRAME_RE = re.compile(r"^(?P<file>[\w./\\-]+\.py):(?P<line>\d+): in (?P<func>\S+)", re.MULTILINE)
RESULT_RE = re.compile(r"^(?P<status>PASSED|FAILED|ERROR) (?P<node>\S+?)(?:\s|$)", re.MULTILINE)


@dataclass(frozen=True)
class Ranked:
    symbol: str  # identifiant de symbole (fichier::qualname)
    score: float


def rrf_fuse(rankings: Iterable[list[str]], k: int = RRF_K) -> list[Ranked]:
    """Reciprocal Rank Fusion : score = somme de 1/(k + rang), rang à partir de 1."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, sym in enumerate(ranking, start=1):
            scores[sym] = scores.get(sym, 0.0) + 1.0 / (k + pos)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [Ranked(sym, round(score, 6)) for sym, score in ordered]


def ochiai(ef: int, ep: int, nf: int) -> float:
    if ef == 0 or nf == 0:
        return 0.0
    return ef / math.sqrt(nf * (ef + ep))


def parse_test_results(pytest_output: str) -> tuple[list[str], list[str]]:
    """Noms de fonctions de test (dernier segment de l'identifiant) échouées et réussies (-rA)."""
    failed: list[str] = []
    passed: list[str] = []
    for m in RESULT_RE.finditer(pytest_output):
        name = m.group("node").split("::")[-1]
        if m.group("status") in {"FAILED", "ERROR"}:
            failed.append(name)
        elif m.group("status") == "PASSED":
            passed.append(name)
    return sorted(set(failed)), sorted(set(passed))


def parse_frames(pytest_output: str) -> list[tuple[str, int]]:
    """Cadres (fichier, ligne) du traceback pytest, dans l'ordre affiché (externe -> interne)."""
    return [
        (m.group("file").replace("\\", "/"), int(m.group("line")))
        for m in FRAME_RE.finditer(pytest_output)
    ]


def stack_ranking(index: RepoIndex, frames: list[tuple[str, int]]) -> list[str]:
    """Symboles touchés par la pile, du plus interne au plus externe, sans doublon."""
    seen: list[str] = []
    for file, line in reversed(frames):
        sym = index.symbol_at(file, line)
        if sym is not None and sym.kind != "module" and sym.id not in seen:
            seen.append(sym.id)
    return seen


def sbfl_ranking(
    index: RepoIndex,
    coverage: dict,
    failed: list[str],
    passed: list[str],
) -> list[str]:
    """Classement Ochiai des fonctions de l'index d'après la couverture par test.

    ``coverage`` : sortie de ``coverage json --show-contexts``. Chaque ligne exécutée porte la
    liste des contextes (noms de fonctions de test) qui l'ont exécutée.
    """
    nf = len(failed)
    fail_set, pass_set = set(failed), set(passed)
    covered: dict[str, set[str]] = {}  # test -> ensemble de (fichier, ligne)
    for rel, data in coverage.get("files", {}).items():
        contexts = data.get("contexts", {})
        for line, names in contexts.items():
            for name in names:
                if name:
                    # libellé coverage : « module.fonction » ; on garde le nom de fonction.
                    func = name.split(".")[-1]
                    covered.setdefault(func, set()).add((rel.replace("\\", "/"), int(line)))
    scores: dict[str, float] = {}
    for sym in index.symbols.values():
        if sym.kind == "module":
            continue
        lines = {(sym.file, n) for n in range(sym.start_line, sym.end_line + 1)}
        ef = sum(1 for t in fail_set if covered.get(t, set()) & lines)
        ep = sum(1 for t in pass_set if covered.get(t, set()) & lines)
        score = ochiai(ef, ep, nf)
        if score > 0:
            scores[sym.id] = score
    return [sid for sid, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))]


def bm25_ranking(index: RepoIndex, query: str, k: int = 20) -> list[str]:
    return [sym.id for sym, _ in index.search(query, k=k) if sym.kind != "module"]


def fuse_candidates(
    index: RepoIndex,
    issue_text: str,
    frames: list[tuple[str, int]],
    coverage: dict | None,
    failed: list[str],
    passed: list[str],
    top: int = 5,
) -> list[Ranked]:
    rankings = [bm25_ranking(index, issue_text), stack_ranking(index, frames)]
    if coverage is not None:
        rankings.append(sbfl_ranking(index, coverage, failed, passed))
    return rrf_fuse(rankings)[:top]


def load_coverage(text: str) -> dict:
    return json.loads(text)
