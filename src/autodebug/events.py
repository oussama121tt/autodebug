"""Émetteur d'événements du pipeline (suivi en direct par l'interface, relecture).

Le pipeline appelle ``emit(kind, **données)`` à chaque étape. Sans émetteur (``None``), rien ne
change : les appels sont des opérations vides. Chaque événement est une ligne JSON ajoutée à un
journal JSONL, dans le même format d'écriture que le journal des appels LLM (``llm.py``), mais dans
un fichier distinct : ``ReplayClient`` lit le journal LLM ligne à ligne et exige le champ ``node``.

Anti-fuite : ``sanitize`` retire toute clé réservée au harnais (la liste
``task_spec.FORBIDDEN_FOR_AGENT`` : patch de référence, patch de tests, listes de tests attendus),
à toute profondeur, avant écriture. L'agent ne les reçoit de toute façon jamais
(``task_spec.agent_view``) ; c'est une seconde barrière, côté affichage. Ce module ne nomme pas ces
champs lui-même (garde-fou ``tests/test_a1_guards.py``).

Arrêt : ``EventEmitter`` porte un drapeau d'annulation vérifié à chaque émission. Une analyse
arrêtée lève ``AnalysisCancelled`` au prochain événement (l'appel LLM ou pytest en cours se termine
d'abord : l'arrêt est coopératif).
"""

from __future__ import annotations

import difflib
import json
import threading
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from autodebug.task_spec import FORBIDDEN_FOR_AGENT

Emit = Callable[..., None]

# Clés jamais écrites dans un journal d'événements (comparaison sans casse).
FORBIDDEN_KEYS = frozenset(
    {k.lower() for k in FORBIDDEN_FOR_AGENT} | {"reference_patch", "gold_patch", "oracle"}
)


class AnalysisCancelled(RuntimeError):
    """L'utilisateur a demandé l'arrêt de l'analyse."""


def noop(kind: str, **data: Any) -> None:
    """Émetteur vide (pipeline sans interface)."""


def sanitize(value: Any) -> Any:
    """Copie de ``value`` sans les clés réservées au harnais (insensible à la casse)."""
    if isinstance(value, dict):
        return {
            k: sanitize(v)
            for k, v in value.items()
            if not (isinstance(k, str) and k.lower() in FORBIDDEN_KEYS)
        }
    if isinstance(value, list | tuple):
        return [sanitize(v) for v in value]
    return value


class EventEmitter:
    """Écrit chaque événement en JSONL (``path``) et le transmet aux abonnés."""

    def __init__(
        self,
        path: Path | None = None,
        listeners: Iterable[Callable[[dict[str, Any]], None]] = (),
        cancel: threading.Event | None = None,
    ) -> None:
        self.path = path
        self.listeners = list(listeners)
        self.cancel = cancel or threading.Event()
        self._lock = threading.Lock()
        self._seq = 0
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, kind: str, **data: Any) -> None:
        if self.cancel.is_set() and kind not in {"run_end", "error"}:
            raise AnalysisCancelled("analyse arrêtée par l'utilisateur")
        with self._lock:
            self._seq += 1
            record = {
                "seq": self._seq,
                "ts": datetime.now().isoformat(timespec="milliseconds"),
                "kind": kind,
                **sanitize(data),
            }
            if self.path is not None:
                with self.path.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        for listener in self.listeners:
            listener(record)


class EventList(list):
    """Liste de messages (``RealSteps.events``) qui émet chaque ajout comme événement « log »."""

    def __init__(self, emit: Emit) -> None:
        super().__init__()
        self._emit = emit

    def append(self, item: Any) -> None:  # type: ignore[override]
        super().append(item)
        self._emit("log", text=str(item))


def read_events(path: Path, start: int = 0) -> list[dict[str, Any]]:
    """Événements à partir de la ligne ``start`` (une ligne pas encore terminée est ignorée)."""
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i < start or not line.endswith("\n"):
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def edit_diff(repo: Path, file: str, search: str, replace: str, context: int = 3) -> str | None:
    """Diff unifié d'une édition SEARCH/REPLACE sur le fichier du dépôt (lecture seule).

    None si le fichier est absent ou si SEARCH n'y figure pas (l'édition ne s'appliquerait pas).
    """
    path = (Path(repo) / file).resolve()
    if Path(repo).resolve() not in path.parents or not path.is_file():
        return None
    original = path.read_text(encoding="utf-8", errors="replace")
    if not search or search not in original:
        return None
    modified = original.replace(search, replace, 1)
    lines = difflib.unified_diff(
        original.splitlines(keepends=True),
        modified.splitlines(keepends=True),
        fromfile=f"a/{file}",
        tofile=f"b/{file}",
        n=context,
    )
    return "".join(lines)
