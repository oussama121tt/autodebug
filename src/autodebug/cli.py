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


def cmd_e2e(args: argparse.Namespace) -> int:
    from autodebug.config import DATA_DIR
    from autodebug.llm import LLMClient, LLMConfig
    from autodebug.pipeline import ReplayClient, render_markdown, run_case

    case = Path(args.case)
    if args.replay:
        llm = ReplayClient(Path(args.replay))
        print(f"mode rejeu : {args.replay} (aucun appel LLM)")
    else:
        journal = Path(args.journal) if args.journal else None
        llm = LLMClient(
            LLMConfig(base_url=args.url, model="qwen3.5-2b", max_tokens=1500, timeout_s=900),
            log_path=journal,
        )
        print(f"mode direct : serveur {args.url}, journal {journal}")
    final, steps = run_case(case, llm)
    report = Path(args.out) if args.out else DATA_DIR / "reports" / f"{case.name}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_bytes(render_markdown(case.name, final, steps).encode("utf-8"))
    print(f"statut : {final.get('status')}")
    for event in steps.events:
        print(f"  - {event}")
    for c in final.get("candidates", [])[:3]:
        print(f"  candidat : {c['file']} :: {c['symbol']} ({c['score']:.4f})")
    print(f"rapport : {report}")
    return 0 if final.get("status") == "termine" else 1


def cmd_ui(args: argparse.Namespace) -> int:
    from autodebug.ui.server import HostRefused, check_host, run

    try:
        check_host(args.host)
    except HostRefused as exc:
        print(exc)
        return 2
    run(args.host, args.port, dev=args.dev)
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

    p_e2e = sub.add_parser("e2e", help="pipeline complet sur un cas jouet (LLM ou rejeu)")
    p_e2e.add_argument("case", help="dossier du cas (contient repo/ et issue.txt)")
    p_e2e.add_argument("--url", default="http://127.0.0.1:8080", help="serveur llama-server")
    p_e2e.add_argument("--journal", help="journal JSONL des appels LLM (mode direct)")
    p_e2e.add_argument("--replay", help="rejoue ce journal JSONL sans LLM")
    p_e2e.add_argument("--out", help="fichier Markdown du rapport")
    p_e2e.set_defaults(func=cmd_e2e)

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

    p_ui = sub.add_parser("ui", help="interface graphique locale (http://127.0.0.1:8765)")
    p_ui.add_argument("--port", type=int, default=8765, help="port d'écoute (défaut 8765)")
    p_ui.add_argument(
        "--host", default="127.0.0.1", help="adresse d'écoute : seule 127.0.0.1 est acceptée"
    )
    p_ui.add_argument(
        "--dev", action="store_true", help="mode développement : guide de style (/guide) visible"
    )
    p_ui.set_defaults(func=cmd_ui)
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
