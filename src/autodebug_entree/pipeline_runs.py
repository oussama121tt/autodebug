"""Analyses de la vue « pipeline » : en direct (9B local) ou en rejeu d'un journal enregistré.

Le direct réutilise tel quel le gestionnaire de la couche d'entrée (``EntryRunManager`` : bug jouet
et dossier local). Le rejeu est ajouté ici, hors du gel : le pipeline gelé (``run_case``) tourne
avec ``ReplayClient``, qui relit les réponses du modèle d'un journal LLM enregistré ; les tests
(reproduction, localisation, validation) sont réellement exécutés. Les événements sont écrits par
le même ``EventEmitter`` que le direct : la page lit donc la même source dans les deux modes.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from autodebug.config import DATA_DIR
from autodebug.events import AnalysisCancelled, EventEmitter
from autodebug.ui import runs
from autodebug_entree.ui_runs import EntryRunManager

LOGS_DIR = DATA_DIR / "logs"


ECART_SESSION_S = 120  # au-delà, deux appels LLM consécutifs appartiennent à deux analyses


def sessions(lignes: list[str]) -> list[list[str]]:
    """Découpe un journal LLM en analyses successives.

    ``e2e --journal`` ajoute à la fin du fichier : un même journal peut contenir plusieurs
    analyses, et ``ReplayClient`` prendrait alors les premières réponses de chaque nœud, mêlant des
    analyses différentes. Deux appels séparés de plus de ``ECART_SESSION_S`` secondes sont
    attribués à deux analyses distinctes.
    """
    out: list[list[str]] = []
    precedent: datetime | None = None
    for ligne in lignes:
        if not ligne.strip():
            continue
        try:
            ts = datetime.fromisoformat(json.loads(ligne)["ts"])
        except (ValueError, KeyError, TypeError):
            continue
        if precedent is None or (ts - precedent).total_seconds() > ECART_SESSION_S:
            out.append([])
        out[-1].append(ligne)
        precedent = ts
    return out


def journaux(case: str, runs_root: Path | None = None, logs_dir: Path | None = None) -> list[dict]:
    """Analyses enregistrées (journaux LLM) d'un bug jouet, de la plus récente à la plus ancienne.

    Sources : ``data/logs/e2e_<cas>.jsonl`` (commande ``e2e --journal``) et le ``llm.jsonl`` des
    analyses lancées depuis une interface (``data/ui_runs/<id>/``), hors rejeux. Chaque entrée est
    UNE analyse (voir ``sessions``), avec ses lignes de journal.
    """
    runs_root = runs_root or runs.RUNS_DIR
    logs_dir = logs_dir or LOGS_DIR
    found: list[tuple[Path, str | None]] = []  # (journal, modèle qui l'a écrit, s'il est connu)
    e2e = logs_dir / f"e2e_{case}.jsonl"
    if e2e.is_file():
        found.append((e2e, None))
    if runs_root.is_dir():
        for d in runs_root.iterdir():
            llm = d / "llm.jsonl"
            meta = d / "meta.json"
            if not (llm.is_file() and meta.is_file()):
                continue
            try:
                m = json.loads(meta.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if m.get("case") == case and m.get("mode") != "rejeu":
                modele = m.get("model")
                try:
                    vm = json.loads((d / "vue_meta.json").read_text(encoding="utf-8"))
                    modele = vm.get("modele") or modele
                except (OSError, ValueError):
                    pass
                found.append((llm, modele))
    out = []
    for p, modele in found:
        nom = f"{p.parent.name}/{p.name}" if p.name == "llm.jsonl" else p.name
        lignes = p.read_text(encoding="utf-8").splitlines()
        for i, session in enumerate(sessions(lignes)):
            quand = datetime.fromisoformat(json.loads(session[0])["ts"])
            n = len(session)
            out.append(
                {
                    "cle": f"{p.resolve()}#{i}",
                    "origine": f"{nom}, analyse du {quand:%d/%m %H:%M}",
                    "quand": quand,
                    "lignes": session,
                    "modele": modele,
                    "libelle": f"{quand:%d/%m %H:%M} — {nom} ({n} réponse{'s' if n > 1 else ''})",
                }
            )
    return sorted(out, key=lambda j: j["quand"], reverse=True)


class PipelineRunManager(EntryRunManager):
    """Direct (hérité) + rejeu d'un journal LLM sur un bug jouet."""

    def __init__(self, *args, replay_worker=None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._replay_worker = replay_worker or _replay_worker

    def start_replay(
        self, case: str, lignes: list[str], origine: str, modele: str | None = None
    ) -> tuple[runs.Run | None, str]:
        """Rejoue UNE analyse enregistrée (``lignes`` : ses lignes de journal LLM)."""
        cases = {c["name"]: c for c in runs.toy_cases()}
        if case not in cases:
            return None, f"cas jouet inconnu : {case}"
        if not lignes:
            return None, "journal vide"
        issue = cases[case]["issue"]  # le rejeu relit des réponses obtenues sur cette issue
        with self._lock:
            if self.active() is not None:
                return None, "une analyse est déjà en cours : attendez sa fin ou arrêtez-la"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            run_id = f"{stamp}-rejeu-{case}".lower().replace(".", "-")
            path = self.root / run_id
            path.mkdir(parents=True, exist_ok=False)
            (path / "issue.txt").write_text(issue, encoding="utf-8", newline="\n")
            (path / "journal_rejoue.jsonl").write_text(
                "\n".join(lignes) + "\n", encoding="utf-8", newline="\n"
            )
            meta = {
                "source": "toy",
                "case": case,
                "mode": "rejeu",
                "journal": origine,
                "modele_origine": modele,
                "model": "rejeu",
                "id": run_id,
            }
            (path / "meta.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8", newline="\n"
            )
            run = runs.Run(run_id, path)
            emitter = EventEmitter(run.events_path, cancel=run.cancel)
            run.emitter = emitter
            emitter("run_start", source="toy", case=case, model="rejeu", issue=issue)
            run.thread = threading.Thread(
                target=self._replay_worker,
                args=(run, runs.TOYBUGS_DIR / case, path / "journal_rejoue.jsonl", emitter),
                name=f"analyse-{run_id}",
                daemon=True,
            )
            self.runs[run_id] = run
            run.thread.start()
            return run, ""


def _replay_worker(run: runs.Run, case_dir: Path, journal: Path, emitter: EventEmitter) -> None:
    from autodebug.pipeline import ReplayClient, run_case

    try:
        final, _steps = run_case(
            case_dir,
            ReplayClient(journal),
            repo=case_dir / "repo",
            issue_file=run.dir / "issue.txt",
            emitter=emitter,
        )
        runs._finish(run, emitter, str(final.get("status") or "termine"), final.get("statut_patch"))
    except AnalysisCancelled:
        runs._finish(run, emitter, "arrete")
    except Exception as exc:  # la page doit toujours voir une fin d'analyse
        emitter("error", message=f"{type(exc).__name__} : {exc}")
        runs._finish(run, emitter, "erreur")
