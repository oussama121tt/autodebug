"""Bac à sable Podman : conteneur (réseau coupé, mémoire limitée), même interface que LocalSandbox.

- Conteneur « sleep infinity » à partir de l'image du dépôt (SWE-rebench : dépôt dans /testbed,
  git, environnement conda « testbed »). Réseau coupé (``network_mode="none"``), ``mem_limit``
  (défaut 4 Go).
- ``run`` : exécution dans l'environnement conda, avec délai via ``timeout``.
- ``write`` / ``read`` : archives tar via l'API (pas de montage de l'hôte).
- ``reset(keep)`` : ``git checkout -- .`` puis ``git clean -fd`` (fichiers de ``keep`` exclus)
  (leur contenu est préservé).
- ``close`` : suppression du conteneur. Les images ne sont pas supprimées ici.

Le moteur est l'API compatible Docker de Podman (npipe sous Windows, SDK Python ``docker``).
"""

from __future__ import annotations

import contextlib
import io
import posixpath
import tarfile
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from autodebug.sandbox import EditError, ExecResult, SandboxError

PIPE = "npipe:////./pipe/docker_engine"
ENV_PREFIX = "source /opt/miniconda3/bin/activate && conda activate testbed && cd {wd} && "


@dataclass
class PodmanTimings:
    create_s: float = 0.0
    start_s: float = 0.0
    exec_s: list[float] = field(default_factory=list)


@dataclass(frozen=True)
class PodmanEdit:
    file: str
    search: str
    replace: str


class PodmanSandbox:
    BACKEND = "podman (conteneur, réseau coupé)"

    def __init__(
        self,
        image: str,
        *,
        client=None,
        workdir: str = "/testbed",
        mem_limit: str = "4g",
        timeout_s: float = 180.0,
        name: str | None = None,
    ) -> None:
        import docker  # import local : extra « sandbox »

        self.client = client or docker.DockerClient(base_url=PIPE, timeout=600)
        self.image = image
        self.workdir = workdir
        self.timeout_s = timeout_s
        self.timings = PodmanTimings()
        self._closed = False
        t0 = time.perf_counter()
        self.container = self.client.containers.create(
            image,
            command=["sleep", "infinity"],
            working_dir=workdir,
            network_mode="none",
            mem_limit=mem_limit,
            name=name,
        )
        self.timings.create_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        self.container.start()
        self.timings.start_s = time.perf_counter() - t1

    # ---------- interface ----------

    def _rel(self, rel: str) -> str:
        p = posixpath.normpath(posixpath.join(self.workdir, rel))
        if not (p == self.workdir or p.startswith(self.workdir + "/")):
            raise SandboxError(f"chemin hors du bac à sable refusé : {rel}")
        return p

    def _sh(self, script: str, timeout_s: float | None = None) -> ExecResult:
        self._check_open()
        cmd = ["bash", "-lc", ENV_PREFIX.format(wd=self.workdir) + script]
        t0 = time.perf_counter()
        res = self.container.exec_run(cmd, demux=True)
        self.timings.exec_s.append(time.perf_counter() - t0)
        out, err = res.output if res.output else (b"", b"")
        return ExecResult(
            res.exit_code,
            (out or b"").decode("utf-8", "replace"),
            (err or b"").decode("utf-8", "replace"),
            timed_out=False,
        )

    def run(self, args: list[str], timeout_s: float | None = None) -> ExecResult:
        """Exécute ``python <args>`` dans le conteneur (environnement testbed)."""
        import shlex

        limit = int(timeout_s or self.timeout_s)
        # Pas de réinstallation (réseau coupé) : le dépôt est sur PYTHONPATH (racine et src/,
        # « src layout »). Sans cela, « import paquet » échoue si le paquet n'est pas installé.
        cmd = "PYTHONPATH=.:src timeout {t} python {args}".format(
            t=limit, args=" ".join(shlex.quote(a) for a in args)
        )
        res = self._sh(cmd)
        return ExecResult(res.returncode, res.stdout, res.stderr, timed_out=res.returncode == 124)

    def _put(self, rel: str, data: bytes, *, absolute: bool = False) -> None:
        # ``absolute`` : chemin hors dépôt (ex. /tmp pour un diff) ; sinon confiné au dépôt.
        path = rel if absolute else self._rel(rel)
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            info = tarfile.TarInfo(name=posixpath.basename(path))
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
        buf.seek(0)
        self.container.put_archive(posixpath.dirname(path), buf.getvalue())

    def write(self, rel: str, content: str) -> None:
        self._check_open()
        self._sh(f"mkdir -p \"$(dirname '{self._rel(rel)}')\"")
        self._put(rel, content.encode("utf-8"))

    def read(self, rel: str) -> str:
        self._check_open()
        bits, _ = self.container.get_archive(self._rel(rel))
        raw = b"".join(bits)
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            member = tar.getmembers()[0]
            return tar.extractfile(member).read().decode("utf-8")

    def apply(self, edits: Iterable[PodmanEdit]) -> None:
        """Édits SEARCH/REPLACE, tout ou rien (comme LocalSandbox.apply)."""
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

    def apply_patch(self, diff: str) -> ExecResult:
        """Applique un diff git (patch de référence ou de tests) avec ``git apply``."""
        self._check_open()
        self._put("/tmp/_autodebug.diff", diff.encode("utf-8"), absolute=True)
        return self._sh("git apply --whitespace=nowarn /tmp/_autodebug.diff")

    def reset(self, keep: Iterable[str] = ()) -> None:
        """Restaure le dépôt ; les fichiers de ``keep`` gardent leur contenu courant."""
        self._check_open()
        keep_list = [PurePosixPath(k).as_posix() for k in keep]
        preserved = {}
        for rel in keep_list:
            with contextlib.suppress(Exception):  # fichier absent : rien à préserver
                preserved[rel] = self.read(rel)
        excludes = " ".join(f"-e '{k}'" for k in keep_list)
        res = self._sh(f"git checkout -- . && git clean -fd {excludes}")
        if res.returncode not in (0, None):
            raise SandboxError(f"reset échoué : {res.stderr[-300:]}")
        for rel, content in preserved.items():
            self.write(rel, content)

    def close(self) -> None:
        if not self._closed:
            try:
                self.container.remove(force=True)
            finally:
                self._closed = True

    def __enter__(self) -> PodmanSandbox:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _check_open(self) -> None:
        if self._closed:
            raise SandboxError("bac à sable fermé")
