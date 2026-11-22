"""Bac à sable Podman : conteneur (réseau coupé, mémoire limitée), interface de LocalSandbox.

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


def _api(fn, *args, attempts: int = 4, **kwargs):
    """Appel à l'API Podman avec réessai borné (connexions HTTP coupées de temps en temps)."""
    import requests

    last: Exception | None = None
    for n in range(attempts):
        try:
            return fn(*args, **kwargs)
        except requests.exceptions.ConnectionError as exc:
            last = exc
            time.sleep(3 * (n + 1))
    raise last  # type: ignore[misc]


def pull_image(repo: str, *, attempts: int = 3) -> float:
    """Pull via la CLI ``podman pull`` (plus stable que le flux HTTP du SDK sur ce poste).

    Renvoie la durée du pull (secondes). Réessaie si le pull échoue (coupure transitoire).
    """
    import subprocess

    last = ""
    for _ in range(attempts):
        t0 = time.perf_counter()
        res = subprocess.run(
            ["podman", "pull", f"docker.io/{repo}:latest"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode == 0:
            return round(time.perf_counter() - t0, 1)
        last = (res.stderr or res.stdout)[-300:]
        time.sleep(10)
    raise RuntimeError(f"podman pull échoué après {attempts} essais ({repo}) : {last}")


# Images SWE-rebench : environnement conda « testbed ». Images SWE-bench-Live : Python système,
# sans conda. Le préfixe n'active conda que s'il existe.
ENV_PREFIX = (
    "if [ -f /opt/miniconda3/bin/activate ]; then "
    "source /opt/miniconda3/bin/activate && conda activate testbed; fi; cd {wd} && "
)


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
        network: str = "none",
    ) -> None:
        """``network`` : « none » (défaut, coupé) ou « bridge », pour la seule installation
        de la spécification ; appeler ``cut_network()`` ensuite."""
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
            network_mode=network,
            mem_limit=mem_limit,
            name=name,
        )
        self.timings.create_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        self.container.start()
        self.timings.start_s = time.perf_counter() - t1

    def cut_network(self) -> bool:
        """Déconnecte le conteneur de tout réseau. Renvoie True si le réseau est bien coupé."""
        _api(self.container.reload)
        for name in list((self.container.attrs.get("NetworkSettings") or {}).get("Networks") or {}):
            with contextlib.suppress(Exception):
                _api(self.client.networks.get(name).disconnect, self.container, force=True)
        _api(self.container.reload)
        res = self._sh("getent hosts pypi.org >/dev/null 2>&1; echo $?")
        return res.stdout.strip() != "0"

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
        res = _api(self.container.exec_run, cmd, demux=True)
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
        # Aucune variable ad hoc : l'environnement de test est celui de la spécification (install
        # faite une fois par ``install``, voir eval/swe_harness.py).
        cmd = "timeout {t} python {args}".format(
            t=limit, args=" ".join(shlex.quote(a) for a in args)
        )
        res = self._sh(cmd)
        return ExecResult(res.returncode, res.stdout, res.stderr, timed_out=res.returncode == 124)

    def shell(self, cmd: str, timeout_s: float | None = None) -> ExecResult:
        """Exécute une ligne de shell (commande de test), environnement testbed."""
        limit = int(timeout_s or self.timeout_s)
        return self._long(cmd, limit)

    def run_script(self, script: str, timeout_s: float | None = None) -> ExecResult:
        """Exécute un script shell (plusieurs commandes) écrit dans un fichier, sous bash.

        Le délai et les opérateurs s'appliquent au script entier.
        """
        self._check_open()
        limit = int(timeout_s or self.timeout_s)
        tag = f"ad{time.time_ns()}"
        self._put(f"/tmp/{tag}.sh", script.encode("utf-8"), absolute=True)
        return self._long(f"bash /tmp/{tag}.sh", limit, tag=tag)

    def _long(self, cmd: str, limit: int, tag: str | None = None) -> ExecResult:
        """Commande longue : lancée en arrière-plan dans le conteneur, puis interrogée.

        Une exécution HTTP qui dure plusieurs minutes est coupée par l'API Podman sur ce poste.
        Le code de sortie est écrit dans un fichier ; on interroge par appels courts.
        """
        tag = tag or f"ad{time.time_ns()}"
        if tag and not cmd.startswith("bash /tmp/"):
            self._put(f"/tmp/{tag}.sh", f"{cmd}\n".encode(), absolute=True)
            cmd = f"bash /tmp/{tag}.sh"
        launch = (
            ENV_PREFIX.format(wd=self.workdir)
            + f"nohup timeout {limit} {cmd} > /tmp/{tag}.out 2>&1; echo $? > /tmp/{tag}.rc"
        )
        self.container.exec_run(["bash", "-lc", launch], detach=True)
        deadline = time.monotonic() + limit + 60
        rc_text = ""
        while time.monotonic() < deadline:
            time.sleep(5)
            rc_text = self._sh(f"cat /tmp/{tag}.rc 2>/dev/null").stdout.strip()
            if rc_text:
                break
        if not rc_text:
            return ExecResult(None, "", "délai dépassé (suivi)", timed_out=True)
        out = self._sh(f"cat /tmp/{tag}.out 2>/dev/null").stdout
        rc = int(rc_text) if rc_text.lstrip("-").isdigit() else 1
        return ExecResult(rc, out, "", timed_out=rc == 124)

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
        _api(self.container.put_archive, posixpath.dirname(path), buf.getvalue())

    def write(self, rel: str, content: str) -> None:
        self._check_open()
        self._sh(f"mkdir -p \"$(dirname '{self._rel(rel)}')\"")
        self._put(rel, content.encode("utf-8"))

    def read(self, rel: str) -> str:
        self._check_open()
        bits, _ = _api(self.container.get_archive, self._rel(rel))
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
        if diff and not diff.endswith("\n"):  # sans saut de ligne final : « corrupt patch »
            diff += "\n"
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
        # Les *.egg-info de l'installation éditable sont conservés (sinon l'import casse).
        res = self._sh(f"git checkout -- . && git clean -fd -e '*.egg-info' {excludes}")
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
