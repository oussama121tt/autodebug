"""Pipeline A1 dans Podman : le dépôt vit dans le conteneur de la tâche.

- ``copy_repo_to_host`` : copie du dépôt (sans .git) sur l'hôte, pour l'indexation seulement.
- ``TaskContainer`` : UN conteneur par tâche (mem_limit 3 Go, réseau coupé), installé une fois
  (``INSTALL_CMD``). Chaque usage (reproduction, SBFL, validation) passe par ``reset`` : le dépôt
  revient à l'état de base, les ``*.egg-info`` sont conservés.
- La fabrique ``TaskContainer.factory`` est passée à RealSteps comme ``sandbox_factory``.
"""

from __future__ import annotations

import io
import re
import tarfile
from pathlib import Path
from typing import Any

from autodebug.sandbox_podman import PodmanSandbox
from autodebug.task_spec import install_script

SKIP_DIRS = {".pytest_cache", "__pycache__", ".tox", ".nox", ".mypy_cache", ".ruff_cache"}
INVALID_WIN = re.compile(r'[<>:"|?*\x00-\x1f]|[. ]$')


def copy_repo_to_host(image: str, client: Any, dest: Path, workdir: str = "/testbed") -> Path:
    """Copie le dépôt du conteneur vers ``dest`` (sans .git). Pour l'indexation uniquement."""
    dest.mkdir(parents=True, exist_ok=True)
    container = client.containers.create(image, command=["sleep", "infinity"], network_mode="none")
    try:
        container.start()
        bits, _ = container.get_archive(workdir)
        raw = b"".join(bits)
        prefix = workdir.strip("/") + "/"
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            for member in tar.getmembers():
                name = member.name
                if not name.startswith(prefix) or "/.git" in name:
                    continue
                rel = name[len(prefix) :]
                if not rel or rel.startswith("/") or ".." in Path(rel).parts:
                    continue
                parts = rel.split("/")
                if any(p in SKIP_DIRS for p in parts) or any(INVALID_WIN.search(p) for p in parts):
                    # Caches, et noms impossibles sous Windows (« : » de .pytest_cache).
                    continue
                target = dest / rel
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(member).read())
    finally:
        container.remove(force=True)
    return dest


class _Lease:
    """Usage ponctuel du conteneur de tâche : dépôt remis à l'état de base à la sortie."""

    def __init__(self, sb: PodmanSandbox, timeout_s: float | None) -> None:
        self.sb = sb
        if timeout_s:
            sb.timeout_s = timeout_s

    def __enter__(self) -> PodmanSandbox:
        self.sb.reset(keep=[])
        return self.sb

    def __exit__(self, *exc) -> None:
        self.sb.reset(keep=[])


class TaskContainer:
    """Un conteneur par tâche, installé une fois. Ferme-le avec ``close()``."""

    def __init__(
        self,
        image: str,
        client: Any,
        spec: dict[str, Any],
        *,
        requirements: str | None = None,
        mem_limit: str = "3g",
        name: str | None = None,
    ):
        # Réseau ouvert seulement pendant l'installation de la spécification ; coupé ensuite.
        self.sb = PodmanSandbox(
            image, client=client, mem_limit=mem_limit, name=name, network="bridge"
        )
        self.spec = spec
        self.requirements: str | None = requirements
        self.install_rc: int | None = None
        self.network_cut: bool = False

    def install(self, extra_pip: tuple[str, ...] = ()) -> int:
        """Installation de la spécification ; ``extra_pip`` : outils de l'agent (ex. coverage
        pour la SBFL), installés après, réseau encore ouvert. Échec d'un extra : non bloquant."""
        script = install_script(self.spec, self.requirements)
        if extra_pip:
            pkgs = " ".join(extra_pip)
            extra = f"(python -m pip install {pkgs}) >> /tmp/install.log 2>&1"
            script = script.removesuffix("exit 0") + extra + "\nexit 0"
        res = self.sb.run_script(script, timeout_s=1800)
        self.install_rc = res.returncode
        self.network_cut = self.sb.cut_network()
        return self.install_rc

    def factory(self, source: Any = None, timeout_s: float | None = None) -> _Lease:
        """Fabrique pour RealSteps / validate_patch : ``factory(source, timeout_s=...)``."""
        return _Lease(self.sb, timeout_s)

    def close(self) -> None:
        self.sb.close()
