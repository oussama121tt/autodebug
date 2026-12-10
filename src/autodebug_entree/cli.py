"""CLI d'entrée : ajoute ``run`` (dossier local ou URL GitHub) sans modifier autodebug.cli.

Les commandes historiques (``index``, ``search``, ``e2e``, ``--version``) sont déléguées telles
quelles à ``autodebug.cli``. Seule la nouvelle commande ``run`` est définie ici, dans la couche
d'entrée non gelée. ``ui`` lance l'interface enrichie de cette couche ; ``pipeline`` lance la vue
simple du pipeline (5 étapes, rejeu possible).
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from autodebug import cli as cli_gel


def build_run_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autodebug-entree", description="Analyse locale : dossier ou dépôt GitHub public"
    )
    sub = parser.add_subparsers(dest="commande")

    p_run = sub.add_parser("run", help="analyser un dossier local ou un dépôt GitHub public")
    source = p_run.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo-path", help="dossier local existant (option a)")
    source.add_argument(
        "--repo-url",
        help="URL GitHub publique https://github.com/<propriétaire>/<dépôt> (option b)",
    )
    p_run.add_argument("--ref", help="branche, tag ou commit optionnel (avec --repo-url)")
    p_run.add_argument("--issue", help="description du bug")
    p_run.add_argument("--issue-file", help="description du bug lue dans un fichier")
    p_run.add_argument("--url", default="http://127.0.0.1:8080", help="serveur llama-server")
    p_run.add_argument("--model", default="qwen3.5-9b", help="nom envoyé à llama-server")
    p_run.add_argument("--journal", help="journal JSONL des appels LLM")
    p_run.add_argument("--replay", help="rejoue ce journal sans LLM")
    p_run.add_argument("--out", help="rapport Markdown")
    p_run.set_defaults(func=cmd_run)

    p_ui = sub.add_parser("ui", help="interface locale avec les deux entrées")
    p_ui.add_argument("--port", type=int, default=8765)
    p_ui.add_argument("--host", default="127.0.0.1")
    p_ui.add_argument("--dev", action="store_true")
    p_ui.set_defaults(func=cmd_ui)

    p_pl = sub.add_parser(
        "pipeline", help="vue simple du pipeline (5 étapes), en direct ou en rejeu"
    )
    p_pl.add_argument("--port", type=int, default=8765)
    p_pl.add_argument("--host", default="127.0.0.1")
    p_pl.set_defaults(func=cmd_pipeline)
    return parser


def cmd_run(args: argparse.Namespace, *, client=None, runner=None, dest_root=None) -> int:
    """Analyse un dossier local (--repo-path) ou un dépôt GitHub public (--repo-url).

    ``dest_root`` injecte la racine des copies de travail (tests ; défaut ``data/inputs``).
    """
    from autodebug.pipeline import render_markdown
    from autodebug_entree.source_github import GitHubInputError, resolve_repo

    if args.issue_file:
        issue = Path(args.issue_file).read_text(encoding="utf-8")
    else:
        issue = args.issue or ""
    if not issue.strip():
        print("description du bug vide : passer --issue ou --issue-file")
        return 2
    try:
        repo = resolve_repo(
            path=args.repo_path, url=args.repo_url, ref=args.ref, dest_root=dest_root
        )
    except GitHubInputError as exc:
        print(f"entrée refusée : {exc}")
        return 2
    if client is None:
        from autodebug.llm import LLMClient, LLMConfig
        from autodebug.pipeline import ReplayClient

        if args.replay:
            client = ReplayClient(Path(args.replay))
        else:
            client = LLMClient(
                LLMConfig(base_url=args.url, model=args.model, max_tokens=1500, timeout_s=900),
                log_path=Path(args.journal) if args.journal else None,
            )
    if runner is None:
        from autodebug.pipeline import run_case

        runner = run_case
    source = "github" if args.repo_url else "local"
    print(f"analyse : dossier local {repo} (source : {source})")
    with tempfile.TemporaryDirectory(prefix="autodebug-input-") as tmp:
        case_dir = Path(tmp)
        issue_file = case_dir / "issue.txt"
        issue_file.write_text(issue, encoding="utf-8", newline="\n")
        final, steps = runner(case_dir, client, repo=repo, issue_file=issue_file)
    print(f"statut : {final.get('status')}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_markdown(repo.name, final, steps), encoding="utf-8", newline="\n")
        print(f"rapport : {out}")
    return 0 if final.get("status") == "termine" else 1


def cmd_ui(args: argparse.Namespace) -> int:
    """Lance le serveur historique avec ``create_app`` remplacé par la couche d'entrée."""
    from autodebug.ui import app as app_gel
    from autodebug.ui.server import run
    from autodebug_entree.ui_app import create_app

    app_gel.create_app = create_app  # le serveur gelé importe create_app à l'intérieur de run()
    run(args.host, args.port, dev=args.dev)
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    """Vue « pipeline » : une page, les 5 étapes de l'agent et leur résultat (hors du gel)."""
    from autodebug_entree.pipeline_app import run

    print(f"vue pipeline : http://{args.host}:{args.port}/")
    run(args.host, args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    args_list = sys.argv[1:] if argv is None else list(argv)
    if args_list and args_list[0] in {"run", "ui", "pipeline"}:
        args = build_run_parser().parse_args(args_list)
        if not hasattr(args, "func"):
            build_run_parser().print_help()
            return 0
        return args.func(args)
    return cli_gel.main(args_list)


if __name__ == "__main__":
    raise SystemExit(main())
