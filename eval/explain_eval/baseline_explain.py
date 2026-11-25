"""Explications de la version de référence sur les tâches du final.

Même modèle que A1 (9B, llama-server), **un seul appel**, entrée = issue + top 5 des fonctions de
la localisation de A1 (repli BM25 quand A1 n'en a pas), même mise en forme du code que le nœud
``explain`` de A1, **sans test de reproduction ni résultat d'exécution**. Ni patch de référence, ni
tests cachés : seule la vue autorisée à l'agent est lue (``agent_view``).

Le code des fonctions vient d'un clone minimal du dépôt public au commit de base (pas de Podman).

Usage : python -m eval.explain_eval.baseline_explain      (reprise : les fichiers faits sont sautés)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "eval" / "results" / "final"
OUT = ROOT / "eval" / "results" / "baseline_explain"
# Hors de OUT : build_kit.py lit tous les .json et .jsonl du dossier de sortie.
JOURNAL = ROOT / "data" / "e4" / "baseline_explain_journal.jsonl"
REPOS = ROOT / "data" / "e4" / "explain_repos"
PROMPTS = Path(__file__).resolve().parent / "baseline_prompts"
CODE_MAX = 1200  # identique au nœud explain de A1
TOP = 5


def top_candidats(report: dict[str, Any]) -> tuple[list[str], str]:
    """Top 5 de la localisation de A1 ; repli sur BM25 seul quand A1 n'a pas de candidats."""
    a1 = report.get("a1") or {}
    if a1.get("candidats"):
        return [str(c) for c in a1["candidats"]][:TOP], "localisation A1"
    return [str(c) for c in a1.get("bm25_top") or []][:TOP], "BM25 seul"


def bloc_candidats(index: Any, candidats: list[str]) -> tuple[str, list[str]]:
    """Texte des fonctions (format de A1) et liste des identifiants absents de l'index."""
    blocs, absents = [], []
    for cid in candidats:
        sym = index.symbols.get(cid)
        if sym is None:
            absents.append(cid)
            continue
        blocs.append(f"## {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:CODE_MAX]}")
    return "\n\n".join(blocs), absents


def traiter(iid: str, report: dict[str, Any], llm: Any) -> str:
    from eval.loc_pairs import _rm_tree, clone_at, sparse_checkout
    from eval.swe_harness import load_task

    from autodebug.indexer.repo_index import RepoIndex
    from autodebug.llm import LLMError
    from autodebug.schemas import RootCause
    from autodebug.task_spec import agent_view

    candidats, source = top_candidats(report)
    if not candidats:
        return "ignorée : aucun candidat"
    task = load_task(iid)
    issue = agent_view(task)["problem_statement"] or ""
    depot = REPOS / iid
    try:
        clone_at(task["repo"], task["base_commit"], depot)
        sparse_checkout(depot, task["base_commit"])
        index = RepoIndex(depot, exclude_tests=True)
        index.build()
        texte, absents = bloc_candidats(index, candidats)
    finally:
        _rm_tree(depot)
    if not texte:
        return "ignorée : candidats introuvables dans le dépôt"
    try:
        cause = llm.generate("explain", RootCause, {"issue": issue, "candidates": texte})
    except LLMError as exc:
        return f"échec LLM : {str(exc)[:150]}"
    sortie = {
        "instance_id": iid,
        **cause.model_dump(),
        "source_candidats": source,
        "candidats": candidats,
        "candidats_absents": absents,
    }
    (OUT / f"{iid}.json").write_text(
        json.dumps(sortie, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    return "faite"


def main() -> int:
    from autodebug.llm import LLMClient, LLMConfig

    llm = LLMClient(
        LLMConfig(model="qwen3.5-9b", max_tokens=1500, max_retries=0),
        log_path=JOURNAL,
        prompts_dir=PROMPTS,
    )
    if not llm.health():
        print("llama-server (9B) injoignable sur 127.0.0.1:8080", flush=True)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    ids = (ROOT / "eval" / "sets" / "final.txt").read_text(encoding="utf-8").split()
    etats: dict[str, str] = {}
    for n, iid in enumerate(ids, start=1):
        if (OUT / f"{iid}.json").exists():
            etats[iid] = "faite"
        elif not (REPORTS / f"{iid}.json").exists():
            etats[iid] = "ignorée : pas de rapport du final"
        else:
            report = json.loads((REPORTS / f"{iid}.json").read_text(encoding="utf-8"))
            try:
                etats[iid] = traiter(iid, report, llm)
            except Exception as exc:  # une tâche ne bloque pas les autres
                etats[iid] = f"erreur : {type(exc).__name__}: {str(exc)[:150]}"
        print(f"[{n}/{len(ids)}] {iid} : {etats[iid]}", flush=True)
    (OUT / "etat.log").write_text(
        "".join(f"{i}\t{e}\n" for i, e in etats.items()), encoding="utf-8", newline="\n"
    )
    print(f"faites : {sum(e == 'faite' for e in etats.values())}/{len(ids)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
