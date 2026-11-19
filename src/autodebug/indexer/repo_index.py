"""Index d'un dépôt Python : symboles, graphe d'appels, BM25, cache par hash de contenu."""

from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import bm25s
import networkx as nx

from autodebug.indexer.symbols import Symbol, is_test_path, parse_python_source
from autodebug.indexer.tokens import split_identifiers

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    "build",
    "dist",
    ".tox",
    ".eggs",
    ".mypy_cache",
    ".pytest_cache",
}
MAX_CALL_TARGETS = 5  # un nom ambigu n'ajoute pas plus d'arêtes que cela


@dataclass(frozen=True)
class BuildStats:
    files: int
    symbols: int
    seconds: float
    cache_hits: int


def _iter_py_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel[:-1]):
            continue
        if path.is_file():
            found.append(path)
    return sorted(found)


def _select_for_index(file_syms: list[Symbol], module_fallback: bool) -> list[Symbol]:
    """Symboles retenus pour un fichier. Le pseudo-symbole module n'est gardé que si
    ``module_fallback`` est vrai ET que le fichier n'a aucun symbole non-module."""
    modules = [s for s in file_syms if s.kind == "module"]
    others = [s for s in file_syms if s.kind != "module"]
    if module_fallback and not others:
        return modules
    return others


def _span(sym: Symbol) -> int:
    return sym.end_line - sym.start_line


def _bm25_text(sym: Symbol) -> list[str]:
    if sym.kind == "module":
        name_tokens = split_identifiers(sym.file.replace("/", " ").replace(".", " "))
    else:
        name_tokens = split_identifiers(sym.id.split("::", 1)[-1].replace(".", " "))
    rest = " ".join([sym.signature, sym.docstring, sym.code])
    return name_tokens + name_tokens + split_identifiers(rest)  # le nom compte double


class RepoIndex:
    """Index en mémoire d'un dépôt. Symboles relus du cache si le fichier est inchangé."""

    def __init__(
        self,
        root: Path,
        cache_dir: Path | None = None,
        *,
        module_fallback: bool = False,
        exclude_tests: bool = False,
    ) -> None:
        """``exclude_tests`` : retire les symboles de test (fichiers tests/, test_*.py, *_test.py,
        conftest.py) du corpus BM25 et du graphe. Défaut faux : la recherche générale garde les
        tests, l'agent en a besoin pour la reproduction. Mode prévu pour la localisation seule.
        """
        self.exclude_tests = exclude_tests
        """``module_fallback`` (désactivé par défaut) : un pseudo-symbole module n'est gardé
        que pour les fichiers qui n'ont aucun autre symbole ; il ne concurrence jamais les
        fonctions et classes. Par défaut, les pseudo-symboles module sont absents (comportement v1).
        """
        self.root = Path(root)
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.module_fallback = module_fallback
        self.symbols: dict[str, Symbol] = {}
        self.graph: nx.DiGraph = nx.DiGraph()
        self._order: list[str] = []
        self._retriever: bm25s.BM25 | None = None
        self._by_name: dict[str, list[str]] = defaultdict(list)
        self._by_file: dict[str, list[str]] = defaultdict(list)

    # ---------- construction ----------

    def build(self) -> BuildStats:
        started = time.perf_counter()
        hits = 0
        symbols: dict[str, Symbol] = {}
        files = _iter_py_files(self.root)
        for path in files:
            rel = path.relative_to(self.root).as_posix()
            data = path.read_bytes()
            file_syms, hit = self._symbols_for(rel, data)
            hits += int(hit)
            for sym in _select_for_index(file_syms, self.module_fallback):
                if self.exclude_tests and sym.is_test:
                    continue
                symbols[sym.id] = sym
        self.symbols = symbols
        self._order = sorted(symbols)
        self._index_names_and_files()
        self._build_graph()
        self._build_bm25()
        return BuildStats(
            files=len(files),
            symbols=len(symbols),
            seconds=round(time.perf_counter() - started, 3),
            cache_hits=hits,
        )

    def _symbols_for(self, rel: str, data: bytes) -> tuple[list[Symbol], bool]:
        digest = hashlib.sha256(data).hexdigest()
        cache_file = self.cache_dir / f"{digest}.json" if self.cache_dir else None
        if cache_file is not None and cache_file.exists():
            raw = json.loads(cache_file.read_text(encoding="utf-8"))
            # Même contenu, chemin peut-être différent : on recale chemin, identifiant et is_test.
            syms = [
                Symbol.from_dict(
                    {
                        **s,
                        "file": rel,
                        "id": f"{rel}::{s['id'].split('::', 1)[-1]}",
                        "is_test": is_test_path(rel),
                    }
                )
                for s in raw
            ]
            return syms, True
        syms = parse_python_source(rel, data)
        if cache_file is not None:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps([s.to_dict() for s in syms], ensure_ascii=False), encoding="utf-8"
            )
        return syms, False

    def _index_names_and_files(self) -> None:
        self._by_name = defaultdict(list)
        self._by_file = defaultdict(list)
        for sid in self._order:
            sym = self.symbols[sid]
            self._by_name[sid.split("::", 1)[-1].split(".")[-1]].append(sid)
            self._by_file[sym.file].append(sid)

    def _build_graph(self) -> None:
        self.graph = nx.DiGraph()
        self.graph.add_nodes_from(self._order)
        for sid in self._order:
            sym = self.symbols[sid]
            for callee in sym.calls:
                targets = self._resolve(callee, sym.file)
                for tgt in targets:
                    if tgt != sid:
                        self.graph.add_edge(sid, tgt)

    def _resolve(self, name: str, from_file: str) -> list[str]:
        candidates = self._by_name.get(name, [])
        local = [c for c in candidates if self.symbols[c].file == from_file]
        if local:
            return local
        return candidates[:MAX_CALL_TARGETS]

    def _build_bm25(self) -> None:
        corpus = [_bm25_text(self.symbols[sid]) for sid in self._order]
        if not corpus:
            self._retriever = None
            return
        retriever = bm25s.BM25()
        retriever.index(corpus, show_progress=False)
        self._retriever = retriever

    # ---------- requêtes ----------

    def search(self, query: str, k: int = 10) -> list[tuple[Symbol, float]]:
        """Recherche lexicale BM25 sur les symboles. Renvoie (symbole, score) triés."""
        tokens = split_identifiers(query)
        if not tokens or self._retriever is None:
            return []
        k = min(k, len(self._order))
        docs, scores = self._retriever.retrieve([tokens], k=k, show_progress=False)
        out: list[tuple[Symbol, float]] = []
        for idx, score in zip(docs[0], scores[0], strict=True):
            if score <= 0:
                continue
            out.append((self.symbols[self._order[int(idx)]], float(score)))
        return out

    def find_definition(self, name: str) -> list[Symbol]:
        """Définitions dont le nom final (ou le nom qualifié complet) vaut ``name``."""
        ids = set(self._by_name.get(name.split(".")[-1], []))
        return [self.symbols[i] for i in sorted(ids) if self._matches(i, name)]

    @staticmethod
    def _matches(sid: str, name: str) -> bool:
        qual = sid.split("::", 1)[-1]
        return qual == name or qual.endswith("." + name) or qual == name.split(".")[-1]

    def neighbors(self, symbol_id: str) -> dict[str, list[Symbol]]:
        """Appelants (qui appelle ce symbole) et appelés (ce que ce symbole appelle)."""
        if symbol_id not in self.graph:
            return {"callers": [], "callees": []}
        return {
            "callers": [self.symbols[s] for s in sorted(self.graph.predecessors(symbol_id))],
            "callees": [self.symbols[s] for s in sorted(self.graph.successors(symbol_id))],
        }

    def tests_for(self, symbol_id: str, max_depth: int = 3) -> list[Symbol]:
        """Tests qui atteignent ce symbole par le graphe d'appels inversé, à profondeur bornée."""
        if symbol_id not in self.graph:
            return []
        reverse = self.graph.reverse(copy=False)
        reached = nx.single_source_shortest_path_length(reverse, symbol_id, cutoff=max_depth)
        return [
            self.symbols[s] for s in sorted(reached) if s != symbol_id and self.symbols[s].is_test
        ]

    def skeleton(self, rel_file: str) -> list[str]:
        """Signatures d'un fichier, dans l'ordre, avec numéro de ligne."""
        ids = sorted(self._by_file.get(rel_file, []), key=lambda i: self.symbols[i].start_line)
        return [
            f"{self.symbols[i].start_line}: {self.symbols[i].signature}"
            for i in ids
            if self.symbols[i].kind != "module"
        ]

    def symbol_at(self, rel_file: str, line: int) -> Symbol | None:
        """Symbole le plus interne qui contient la ligne donnée."""
        best: Symbol | None = None
        for sid in self._by_file.get(rel_file, []):
            sym = self.symbols[sid]
            inside = sym.start_line <= line <= sym.end_line
            if inside and (best is None or _span(sym) < _span(best)):
                best = sym
        return best
