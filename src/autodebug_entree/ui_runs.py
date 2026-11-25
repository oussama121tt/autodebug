"""Gestionnaire d'analyses de la couche d'entrée (sous-classe, sans modifier runs.py).

``start_repo`` prépare un run comme ``start_toy`` mais avec un dossier local déjà cloné ou
fourni par l'utilisateur. Le worker appelle le même ``run_case`` que le pipeline historique.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path

from autodebug.events import AnalysisCancelled, EventEmitter
from autodebug.ui import runs


class EntryRunManager(runs.RunManager):
    """RunManager historique + analyse d'un dossier local ou cloné."""

    def __init__(self, *args, worker=None, **kwargs) -> None:
        super().__init__(*args, worker=worker, **kwargs)
        self._worker_entree = worker  # injection de test ; None = vrai worker du pipeline

    def start_repo(
        self,
        repo: Path,
        issue: str,
        model: str,
        *,
        source: str = "local",
        url: str | None = None,
        ref: str | None = None,
    ) -> tuple[runs.Run | None, str]:
        if source not in {"local", "github"}:
            return None, f"source inconnue : {source}"
        if not repo.is_dir():
            return None, f"dossier introuvable : {repo}"
        if not issue.strip():
            return None, "le texte de l'issue est vide"
        with self._lock:
            if self.active() is not None:
                return None, "une analyse est déjà en cours : attendez sa fin ou arrêtez-la"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            slug = re.sub(r"[^a-z0-9-]", "-", repo.name.lower())[:40]
            run_id = f"{stamp}-{slug}"
            path = self.root / run_id
            path.mkdir(parents=True, exist_ok=False)
            (path / "issue.txt").write_text(issue, encoding="utf-8", newline="\n")
            meta = {
                "source": source,
                "repo": str(repo),
                "url": url,
                "ref": ref,
                "model": model,
                "id": run_id,
            }
            (path / "meta.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8", newline="\n"
            )
            run = runs.Run(run_id, path)
            emitter = EventEmitter(run.events_path, cancel=run.cancel)
            run.emitter = emitter
            emitter("run_start", source=source, model=model, issue=issue, repo=str(repo))
            run.thread = threading.Thread(
                target=self._worker_entree or _repo_worker,
                args=(run, repo, model, emitter),
                name=f"analyse-{run_id}",
                daemon=True,
            )
            self.runs[run_id] = run
            run.thread.start()
            return run, ""


def _repo_worker(run: runs.Run, repo: Path, model: str, emitter: EventEmitter) -> None:
    """Analyse d'un dossier local ou cloné : même pipeline, sans oracle ni patch de référence."""
    from autodebug.llm import LLMClient, LLMConfig
    from autodebug.pipeline import run_case
    from autodebug.ui.runs import _finish

    llm = LLMClient(
        LLMConfig(
            base_url=runs.LLM_URL, model=model, max_tokens=1500, timeout_s=900
        ),
        log_path=run.dir / "llm.jsonl",
    )
    try:
        if not llm.health():
            emitter("error", message=f"llama-server ne répond pas sur {runs.LLM_URL}")
            _finish(run, emitter, "erreur")
            return
        final, _steps = run_case(
            run.dir, llm, repo=repo, issue_file=run.dir / "issue.txt", emitter=emitter
        )
        _finish(run, emitter, str(final.get("status") or "termine"), final.get("statut_patch"))
    except AnalysisCancelled:
        _finish(run, emitter, "arrete")
    except Exception as exc:  # l'interface doit toujours voir une fin d'analyse
        emitter("error", message=f"{type(exc).__name__} : {exc}")
        _finish(run, emitter, "erreur")
