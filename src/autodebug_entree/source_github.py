"""Entrée « lien GitHub public » : clone superficiel converti en dossier local git autosuffisant.

Cette couche est **hors** de ``src/autodebug/`` : elle n'est donc pas couverte par le gel
``gel-agent``. Le pipeline reçoit un dossier local, exactement comme avec un chemin donné
par l'utilisateur. Aucun nœud ni prompt de l'agent n'est modifié.

Règles :
- URL strictement ``https://github.com/<propriétaire>/<dépôt>`` (``.git`` et ``/`` finaux
  acceptés) ; aucun jeton, identifiant, port, requête ni fragment ;
- clone ``git clone --depth 1`` ; avec ``ref`` : branche/tag d'abord, puis commit par
  ``fetch --depth 1`` ;
- dépôt refusé au-delà de 500 Mo (mesure du contenu cloné, historique exclu) ;
- l'historique du clone est **remplacé** par ``git init`` + un commit initial : le backend
  Podman utilise ``git apply`` et ``git checkout -- .`` / ``git clean -fd`` pour appliquer
  les patchs et remettre à zéro entre candidats ;
- un dossier local sans ``.git`` est **copié** dans ``data/inputs/<nom>/`` ; le commit initial
  est fait sur cette copie de travail, jamais dans le dossier de l'utilisateur ;
- nettoyage complet de la copie en cas d'échec.

``clone_fn`` et ``git_fn`` sont injectables pour les tests : aucun test unitaire n'accède
au réseau.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from autodebug.config import DATA_DIR

MAX_BYTES = 500 * 1024 * 1024
TIMEOUT_S = 600
INPUTS_DIR = DATA_DIR / "inputs"
_URL_RE = re.compile(r"^/([A-Za-z0-9][A-Za-z0-9_.-]*)/([A-Za-z0-9][A-Za-z0-9_.-]*?)(?:\.git)?/?$")
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
_NOM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_IDENTITE = ("-c", "user.name=autodebug", "-c", "user.email=autodebug@localhost.invalid")


class GitHubInputError(ValueError):
    """URL, référence, clone, taille ou historique local refusé."""


@dataclass(frozen=True)
class CloneResult:
    path: Path
    owner: str
    repo: str
    url: str
    ref: str | None
    size_bytes: int
    commit: str | None = None


def parse_github_url(url: str) -> tuple[str, str]:
    """Valide une URL HTTPS de dépôt GitHub public ; renvoie (propriétaire, dépôt)."""
    from urllib.parse import urlsplit

    raw = (url or "").strip()
    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        raise GitHubInputError(f"URL invalide : {exc}") from exc
    if parts.scheme.lower() != "https" or (parts.hostname or "").lower() != "github.com":
        raise GitHubInputError(
            "seules les URL https://github.com/<propriétaire>/<dépôt> sont acceptées"
        )
    try:
        port = parts.port
    except ValueError as exc:
        raise GitHubInputError(f"port invalide dans l'URL : {exc}") from exc
    if port is not None or parts.username or parts.password:
        raise GitHubInputError(
            "port et identifiants interdits dans l'URL (aucun jeton, dépôt public)"
        )
    if parts.query or parts.fragment:
        raise GitHubInputError("requête et fragment interdits dans l'URL")
    m = _URL_RE.fullmatch(parts.path)
    if not m or ".." in parts.path:
        raise GitHubInputError("chemin attendu : /<propriétaire>/<dépôt>")
    return m.group(1), m.group(2)


def validate_ref(ref: str | None) -> str | None:
    """Branche, tag ou empreinte de commit ; refuse toute option ou traversée git."""
    if ref is None or not ref.strip():
        return None
    value = ref.strip()
    if not _REF_RE.fullmatch(value) or ".." in value or value.endswith("/") or value.endswith("."):
        raise GitHubInputError(f"référence refusée : {value!r}")
    return value


def _dir_size(root: Path) -> int:
    total = 0
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink() and ".git" not in path.parts:
            total += path.stat().st_size
    return total


def _rmtree(path: Path) -> None:
    """Suppression récursive même si des objets Git sont en lecture seule (Windows)."""

    def onerror(func, target, exc):
        with contextlib.suppress(OSError):
            os.chmod(target, stat.S_IWRITE | stat.S_IEXEC)
            func(target)

    with contextlib.suppress(FileNotFoundError):
        shutil.rmtree(path, onerror=onerror)


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in list(env):
        prefixes = ("GIT_ASKPASS", "GIT_SSH", "SSH_", "GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")
        if key.startswith(prefixes):
            env.pop(key, None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def _git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=_git_env(),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitHubInputError(f"git a dépassé {TIMEOUT_S} s") from exc


def _commit_of(root: Path, git=None) -> str | None:
    run = git or _git
    res = run(["rev-parse", "HEAD"], root)
    value = res.stdout.strip() if res.returncode == 0 else ""
    return value if re.fullmatch(r"[0-9a-f]{7,40}", value) else None


def _git_clone(url: str, ref: str | None, dest: Path, git=None) -> str | None:
    """Clone réel : branche/tag, puis repli commit ; renvoie le commit résolu."""
    run = git or _git
    args = ["clone", "--depth", "1", "--no-tags"]
    if ref is not None:
        args += ["--branch", ref]
    res = run([*args, "--", url, str(dest)])
    if res.returncode != 0:
        if ref is None:
            raise GitHubInputError(f"clone refusé : {res.stderr.strip()[:300]}")
        # Une empreinte de commit n'est pas une branche : fetch ciblé.
        with contextlib.suppress(OSError):
            _rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        for step in (
            ["init", "--"],
            ["remote", "add", "origin", url],
            ["fetch", "--depth", "1", "--", "origin", ref],
            ["checkout", "--detach", "FETCH_HEAD"],
        ):
            res = run(step, dest)
            if res.returncode != 0:
                raise GitHubInputError(
                    f"référence {ref!r} introuvable : {res.stderr.strip()[:300]}"
                )
    return _commit_of(dest, run)


def _initialiser_historique(root: Path, git=None) -> None:
    """Remplace tout historique présent par un dépôt git local avec un seul commit initial."""
    run = git or _git
    git_dir = root / ".git"
    if git_dir.exists():
        _rmtree(git_dir)
        if git_dir.exists():
            raise GitHubInputError(f"impossible de supprimer l'historique : {git_dir}")
    etapes = (
        ["init", "-q"],
        ["add", "-A"],
        [*(_IDENTITE), "commit", "-q", "-m", "import initial"],
    )
    for args in etapes:
        res = run(args, root)
        if res.returncode != 0:
            raise GitHubInputError(
                f"historique local impossible ({args[0]}) : {res.stderr.strip()[:300]}"
            )
    if not git_dir.is_dir():
        raise GitHubInputError("git init n'a pas créé de dépôt")


def ensure_git_repo(path: str | Path, *, git=None) -> bool:
    """Crée un commit initial si le dossier n'a pas de ``.git``.

    Réservé à une copie de travail : ``resolve_repo`` appelle toujours ``copier_local`` avant,
    pour ne jamais écrire dans le dossier d'origine de l'utilisateur.
    """
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise GitHubInputError(f"dossier introuvable : {root}")
    if (root / ".git").exists():
        return False
    _initialiser_historique(root, git)
    return True


def _destination(root: Path, owner: str, repo: str) -> Path:
    base = f"{owner}-{repo}"
    candidate = root / base
    n = 2
    while candidate.exists():
        candidate = root / f"{base}-{n}"
        n += 1
    return candidate


def _nom_copie(name: str) -> str:
    """Nom de dossier sûr pour ``data/inputs/<nom>/``."""
    base = Path(name).name
    if not _NOM_RE.fullmatch(base) or base in {".", ".."}:
        base = re.sub(r"[^A-Za-z0-9_.-]", "-", base).strip("-.") or "depot"
    return base


def _destination_locale(root: Path, nom: str) -> Path:
    base = _nom_copie(nom)
    candidate = root / base
    n = 2
    while candidate.exists():
        candidate = root / f"{base}-{n}"
        n += 1
    return candidate


def copier_local(
    source: str | Path,
    *,
    dest_root: Path | None = None,
    git_fn=None,
) -> Path:
    """Copie un dossier utilisateur dans ``data/inputs/<nom>/`` et initialise son historique.

    Le dossier ``source`` n'est jamais modifié : ni ``git init``, ni ajout de fichier, ni
    suppression. La copie exclut tout ``.git`` éventuel avant de recevoir son commit initial.
    """
    local = Path(source).expanduser().resolve()
    if not local.is_dir():
        raise GitHubInputError(f"dossier introuvable : {local}")
    root = Path(dest_root) if dest_root is not None else INPUTS_DIR
    root_resolu = root.expanduser().resolve()
    if root_resolu == local or root_resolu.is_relative_to(local):
        raise GitHubInputError(
            f"le dossier source ne peut pas contenir la copie de travail : {root_resolu}"
        )
    root.mkdir(parents=True, exist_ok=True)
    dest = _destination_locale(root, local.name)
    try:
        shutil.copytree(local, dest, ignore=shutil.ignore_patterns(".git"))
        ensure_git_repo(dest, git=git_fn)
        return dest
    except Exception:
        with contextlib.suppress(OSError):
            _rmtree(dest)
        raise


def clone(
    url: str,
    *,
    ref: str | None = None,
    dest_root: Path | None = None,
    clone_fn=None,
    git_fn=None,
) -> CloneResult:
    """Clone ``url`` dans ``data/inputs/<propriétaire>-<dépôt>/`` et valide la taille."""
    owner, repo = parse_github_url(url)
    ref = validate_ref(ref)
    root = Path(dest_root) if dest_root is not None else INPUTS_DIR
    root.mkdir(parents=True, exist_ok=True)
    dest = _destination(root, owner, repo)
    tmp = root / f".{dest.name}-tmp-{uuid.uuid4().hex[:8]}"
    commit = None
    try:
        if clone_fn is None:
            commit = _git_clone(url, ref, tmp, git_fn)
        else:
            result = clone_fn(url, ref, tmp)
            if result is not None:
                tmp = Path(result)
        if not tmp.is_dir():
            raise GitHubInputError("clone terminé sans dossier")
        size = _dir_size(tmp)
        if size > MAX_BYTES:
            raise GitHubInputError(
                f"dépôt trop volumineux : {size} octets (limite {MAX_BYTES} octets)"
            )
        _initialiser_historique(tmp, git_fn)
        tmp.rename(dest)
        return CloneResult(dest, owner, repo, url.strip(), ref, size, commit)
    except Exception:
        with contextlib.suppress(OSError):
            _rmtree(tmp)
            _rmtree(dest)
        raise


def resolve_repo(
    *,
    path: str | Path | None = None,
    url: str | None = None,
    ref: str | None = None,
    dest_root: Path | None = None,
    clone_fn=None,
    git_fn=None,
) -> Path:
    """Exactement une entrée : dossier local existant OU URL GitHub clonée."""
    if (path is None) == (url is None):
        raise GitHubInputError("donner --repo-path ou --repo-url, pas les deux")
    if path is not None:
        if not str(path).strip():
            raise GitHubInputError("chemin local vide")
        local = Path(path).expanduser().resolve()
        if not local.is_dir():
            raise GitHubInputError(f"dossier introuvable : {local}")
        if (local / ".git").exists():
            return local  # dépôt déjà existant : rien n'est écrit dans le dossier utilisateur
        return copier_local(local, dest_root=dest_root, git_fn=git_fn)
    return clone(str(url), ref=ref, dest_root=dest_root, clone_fn=clone_fn, git_fn=git_fn).path
