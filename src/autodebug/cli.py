"""Point d'entrée en ligne de commande : autodebug index | search."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from autodebug import __version__
from autodebug.config import index_cache_dir
from autodebug.indexer import RepoIndex


def _build(repo: Path, module_fallback: bool = False, exclude_tests: bool = False) -> RepoIndex:
    index = RepoIndex(
        repo,
        cache_dir=index_cache_dir(),
        module_fallback=module_fallback,
        exclude_tests=exclude_tests,
    )
    stats = index.build()
    print(
        f"index : {stats.files} fichiers, {stats.symbols} symboles, "
        f"{stats.seconds} s, cache {stats.cache_hits}/{stats.files}"
    )
    return index


def cmd_index(args: argparse.Namespace) -> int:
    _build(Path(args.path), module_fallback=args.module_fallback, exclude_tests=args.exclude_tests)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    query = Path(args.file).read_text(encoding="utf-8") if args.file else args.query
    if not query:
        print("requête vide : passer une requête ou --file")
        return 2
    index = _build(
        Path(args.path), module_fallback=args.module_fallback, exclude_tests=args.exclude_tests
    )
    results = index.search(query, k=args.k)
    if not results:
        print("aucun résultat")
        return 0
    for rank, (sym, score) in enumerate(results, start=1):
        sig = sym.signature if len(sym.signature) <= 120 else sym.signature[:117] + "..."
        print(f"{rank:2d}. {score:7.3f}  {sym.kind:8s} {sym.file}:{sym.start_line}  {sig}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autodebug", description="Agent de débogage local")
    parser.add_argument("-V", "--version", action="version", version=f"autodebug {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_index = sub.add_parser("index", help="indexer un dépôt Python")
    p_index.add_argument("path", help="chemin du dépôt")
    p_index.add_argument(
        "--module-fallback",
        action="store_true",
        help="option v3 : pseudo-symbole module seulement pour les fichiers sans autre symbole",
    )
    p_index.add_argument(
        "--exclude-tests",
        action="store_true",
        help="option v4 (localisation) : exclut les symboles et fichiers de test",
    )
    p_index.set_defaults(func=cmd_index)

    p_search = sub.add_parser("search", help="rechercher un symbole à partir d'une requête")
    p_search.add_argument("path", help="chemin du dépôt")
    p_search.add_argument("query", nargs="?", default="", help="requête (texte libre)")
    p_search.add_argument("--file", help="lire la requête dans ce fichier (ex. texte d'une issue)")
    p_search.add_argument("-k", type=int, default=10, help="nombre de résultats")
    p_search.add_argument(
        "--module-fallback",
        action="store_true",
        help="option v3 : pseudo-symbole module seulement pour les fichiers sans autre symbole",
    )
    p_search.add_argument(
        "--exclude-tests",
        action="store_true",
        help="option v4 (localisation) : exclut symboles et fichiers de test (sinon tests gardés)",
    )
    p_search.set_defaults(func=cmd_search)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
