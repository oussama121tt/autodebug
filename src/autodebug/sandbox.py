"""Bac à sable : interface run / write / apply / reset(keep) / close.

``LocalSandbox`` est un BACKEND DE DÉVELOPPEMENT SEULEMENT :
- copie temporaire du dépôt, exécution par sous-processus avec le Python du projet ;
- AUCUNE isolation : ni réseau coupé, ni limite de mémoire, ni système de fichiers isolé ;
- ne jamais l'utiliser sur du code non fiable.

La Sandbox Podman (conteneur, réseau coupé, mem_limit, reset par git) viendra sur le Legion
avec la même interface. Le code appelant ne doit pas dépendre du backend.

Sémantique de ``reset(keep)`` : restaurer le dépôt à son état initial (instantané pris à la
création), en supprimant les fichiers ajoutés, sauf ceux listés dans ``keep`` qui gardent leur
contenu courant (ex. le test de reproduction ne doit jamais être effacé).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

IGNORED_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", ".ruff_cache"}


class SandboxError(RuntimeError):
    pass


class EditError(SandboxError):
    """Une édition SEARCH/REPLACE ne s'applique pas (texte absent ou présent plusieurs fois)."""


@dataclass(frozen=True)
class ExecResult:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


@dataclass(frozen=True)
class Edit:
    file: str
    search: str
    replace: str


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(root: Path) -> dict[str, str]:
    """Empreinte (SHA-256) de chaque fichier du dépôt, hors dossiers ignorés."""
    out: dict[str, str] = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(root).parts
        if any(part in IGNORED_DIRS for part in parts[:-1]):
            continue
        out[PurePosixPath(*parts).as_posix()] = _digest(path)
    return out


class LocalSandbox:
    """Copie de travail d'un dépôt, pilotée par sous-processus. Backend de développement."""

    BACKEND = "local-dev (non isolé)"

    def __init__(
        self,
        source: Path,
        *,
        python: str | None = None,
        timeout_s: float = 120.0,
        parent_dir: Path | None = None,
    ) -> None:
        self.source = Path(source)
        self.python = python or sys.executable
        self.timeout_s = timeout_s
        if parent_dir is not None:
            parent_dir.mkdir(parents=True, exist_ok=True)
        self._tmp = Path(tempfile.mkdtemp(prefix="autodebug-sbx-", dir=parent_dir))
        self.root = self._tmp / "repo"
        shutil.copytree(
            self.source,
            self.root,
            ignore=shutil.ignore_patterns(*IGNORED_DIRS),
        )
        self._baseline = _snapshot(self.root)
        self._closed = False

    # ---------- interface ----------

    def _path(self, rel: str) -> Path:
        target = (self.root / rel).resolve()
        if self.root.resolve() not in target.parents and target != self.root.resolve():
            raise SandboxError(f"chemin hors du bac à sable refusé : {rel}")
        return target

    def run(self, args: list[str], timeout_s: float | None = None) -> ExecResult:
        """Exécute ``python <args>`` dans la copie de travail (ex. ["-m", "pytest", "-q"])."""
        self._check_open()
        try:
            proc = subprocess.run(
                [self.python, *args],
                cwd=self.root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s or self.timeout_s,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            return ExecResult(proc.returncode, proc.stdout, proc.stderr, timed_out=False)
        except subprocess.TimeoutExpired as exc:
            out = (
                exc.stdout.decode("utf-8", "replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            err = (
                exc.stderr.decode("utf-8", "replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            return ExecResult(None, out, err, timed_out=True)

    def write(self, rel: str, content: str) -> None:
        self._check_open()
        target = self._path(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))

    def read(self, rel: str) -> str:
        self._check_open()
        return self._path(rel).read_text(encoding="utf-8")

    def apply(self, edits: Iterable[Edit]) -> None:
        """Applique des éditions SEARCH/REPLACE. Tout ou rien : si une échoue, rien n'est écrit."""
        self._check_open()
        staged: dict[str, str] = {}
        for edit in edits:
            current = staged.get(edit.file)
            if current is None:
                current = self.read(edit.file)
            count = current.count(edit.search) if edit.search else 0
            if count != 1:
                raise EditError(f"{edit.file} : SEARCH trouvé {count} fois (attendu : 1)")
            staged[edit.file] = current.replace(edit.search, edit.replace, 1)
        for rel, content in staged.items():
            self.write(rel, content)

    def reset(self, keep: Iterable[str] = ()) -> None:
        """Restaure l'état initial ; les fichiers listés dans ``keep`` gardent leur contenu."""
        self._check_open()
        keep_set = {PurePosixPath(k).as_posix() for k in keep}
        preserved = {
            rel: self._path(rel).read_bytes() for rel in keep_set if self._path(rel).is_file()
        }
        # 1. supprimer les fichiers ajoutés depuis l'instantané (hors keep)
        for rel in list(_snapshot(self.root)):
            if rel not in self._baseline and rel not in keep_set:
                self._path(rel).unlink()
        # 2. rétablir le contenu d'origine des fichiers modifiés (hors keep)
        for rel, digest in self._baseline.items():
            if rel in keep_set:
                continue
            target = self._path(rel)
            if not target.is_file() or _digest(target) != digest:
                src = self.source / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(src.read_bytes())
        # 3. réécrire les fichiers keep avec leur contenu courant
        for rel, data in preserved.items():
            self._path(rel).write_bytes(data)

    def close(self) -> None:
        if not self._closed:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._closed = True

    def __enter__(self) -> LocalSandbox:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _check_open(self) -> None:
        if self._closed:
            raise SandboxError("bac à sable fermé")
