"""Entrée GitHub : validation, clone injecté, historique local et nettoyage — sans réseau."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from autodebug_entree import source_github as sg


class FakeProc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _nb_commits(path: Path) -> int:
    res = subprocess.run(
        ["git", "-C", str(path), "rev-list", "--count", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return int(res.stdout.strip())


def _signature(root: Path) -> tuple[dict[str, str], bool]:
    """Hash de tous les fichiers (contenu) et présence de ``.git``."""
    fichiers = {}
    for chemin in sorted(root.rglob("*")):
        if chemin.is_file():
            rel = chemin.relative_to(root).as_posix()
            fichiers[rel] = hashlib.sha256(chemin.read_bytes()).hexdigest()
    return fichiers, (root / ".git").exists()


def _fake_clone(url, ref, dest):
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "pkg").mkdir()
    (dest / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (dest / "pkg" / "mod.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return dest


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/proprietaire/depot",
        "https://github.com/proprietaire/depot.git",
        "https://github.com/proprietaire/depot/",
        " https://github.com/proprietaire/depot ",
    ],
)
def test_url_valide(url):
    assert sg.parse_github_url(url) == ("proprietaire", "depot")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://github.com/a/b",
        "https://github.com.evil.test/a/b",
        "git@github.com:a/b.git",
        "ssh://git@github.com/a/b",
        "https://user:token@github.com/a/b",
        "https://github.com:443/a/b",
        "https://github.com:abc/a/b",
        "https://github.com/a/b?token=x",
        "https://github.com/a/b#frag",
        "https://github.com/a",
        "https://github.com/a/b/c",
        "https://github.com/a/b/../../c",
        "https://gitlab.com/a/b",
    ],
)
def test_url_refusee_sans_acces_reseau(url):
    with pytest.raises(sg.GitHubInputError):
        sg.parse_github_url(url)


@pytest.mark.parametrize("ref", ["../x", "a b", "-o", "x;rm", "a@{b}", "x\ny", "a/..", "a."])
def test_ref_refusee(ref):
    with pytest.raises(sg.GitHubInputError):
        sg.validate_ref(ref)


def test_ref_acceptee_ou_absente():
    assert sg.validate_ref(None) is None
    assert sg.validate_ref("  ") is None
    assert sg.validate_ref("main") == "main"
    assert sg.validate_ref("feature/Correctif") == "feature/Correctif"
    assert sg.validate_ref("a1b2c3d4e5f60718293a4b5c6d7e8f9012345678") == (
        "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
    )


def test_clone_faux_depot_local_devient_git(tmp_path):
    result = sg.clone(
        "https://github.com/proprietaire/depot",
        dest_root=tmp_path,
        clone_fn=_fake_clone,
    )
    assert result.path == tmp_path / "proprietaire-depot"
    assert (result.path / "pkg" / "mod.py").is_file()
    assert (result.path / ".git").is_dir()
    assert _nb_commits(result.path) == 1
    assert result.size_bytes > 0
    assert result.owner == "proprietaire" and result.repo == "depot"


def test_historique_git_en_lecture_seule_est_remplace(tmp_path):
    def avec_git(url, ref, dest):
        dest.mkdir(parents=True)
        (dest / "mod.py").write_text("x = 1\n", encoding="utf-8")
        objet = dest / ".git" / "objects" / "pack" / "objet"
        objet.parent.mkdir(parents=True)
        objet.write_bytes(b"binaire")
        objet.chmod(0o444)  # objets Git en lecture seule sur Windows
        return dest

    result = sg.clone("https://github.com/a/b", dest_root=tmp_path, clone_fn=avec_git)
    assert not (result.path / ".git" / "objects" / "pack" / "objet").exists()
    assert (result.path / ".git").is_dir()
    assert _nb_commits(result.path) == 1


def test_clone_nom_occupe_pas_ecrase(tmp_path):
    sg.clone("https://github.com/a/b", dest_root=tmp_path, clone_fn=_fake_clone)
    second = sg.clone("https://github.com/a/b", dest_root=tmp_path, clone_fn=_fake_clone)
    assert second.path.name == "a-b-2"


def test_clone_refuse_gros_depot_et_nettoie(tmp_path, monkeypatch):
    monkeypatch.setattr(sg, "MAX_BYTES", 10)

    def gros(url, ref, dest):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "gros.bin").write_bytes(b"x" * 100)
        return dest

    with pytest.raises(sg.GitHubInputError, match="trop volumineux"):
        sg.clone("https://github.com/a/b", dest_root=tmp_path, clone_fn=gros)
    assert list(tmp_path.iterdir()) == []


def test_echec_clone_nettoie(tmp_path):
    def cassé(url, ref, dest):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "partiel.txt").write_text("x", encoding="utf-8")
        raise RuntimeError("clone interrompu")

    with pytest.raises(RuntimeError, match="clone interrompu"):
        sg.clone("https://github.com/a/b", dest_root=tmp_path, clone_fn=cassé)
    assert list(tmp_path.iterdir()) == []


def _git_fake(calls, *, echec_branche=False):
    def git(args, cwd=None):
        calls.append(list(args))
        dest = cwd or (
            Path(args[-1]) if args and args[0] in {"clone", "init"} and cwd is None else None
        )
        if args[0] == "clone":
            dest = Path(args[-1])
            if "--branch" in args and echec_branche:
                return FakeProc(returncode=128, stderr="branche introuvable")
            dest.mkdir(parents=True, exist_ok=True)
            (dest / ".git").mkdir(exist_ok=True)
            (dest / "mod.py").write_text("x = 1\n", encoding="utf-8")
        elif args[0] == "init" and dest is not None:
            dest.mkdir(parents=True, exist_ok=True)
            (dest / ".git").mkdir(exist_ok=True)
        elif args[0] in {"fetch", "checkout"} and cwd is not None:
            (cwd / "mod.py").write_text("x = 1\n", encoding="utf-8")
        return FakeProc(stdout="0123456789abcdef\n")

    return git


def test_git_clone_superficiel_sans_jeton(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("GIT_ASKPASS", "secret")
    result = sg.clone(
        "https://github.com/a/b", dest_root=tmp_path, git_fn=_git_fake(calls)
    )
    assert "--depth" in calls[0] and "1" in calls[0] and "--branch" not in calls[0]
    assert "--" in calls[0] and "https://github.com/a/b" in calls[0]
    assert any(c[0] == "-c" and "commit" in c and "import initial" in c for c in calls)
    assert result.commit == "0123456789abcdef"
    env = sg._git_env()
    assert env["GIT_TERMINAL_PROMPT"] == "0" and "GIT_ASKPASS" not in env


def test_ref_branche_puis_repli_commit(tmp_path):
    calls = []
    result = sg.clone(
        "https://github.com/a/b",
        ref="main",
        dest_root=tmp_path,
        git_fn=_git_fake(calls, echec_branche=True),
    )
    assert calls[0][4:6] == ["--branch", "main"]
    assert any(c[:2] == ["fetch", "--depth"] for c in calls)
    assert any(c[:2] == ["checkout", "--detach"] for c in calls)
    assert result.ref == "main"


def test_timeout_git_refuse(monkeypatch):
    def lent(*a, **k):
        raise subprocess.TimeoutExpired(["git"], 1)

    monkeypatch.setattr(sg.subprocess, "run", lent)
    with pytest.raises(sg.GitHubInputError, match="dépassé"):
        sg._git(["clone", "--depth", "1", "https://github.com/a/b"])


def test_dossier_local_sans_git_recoit_un_commit_initial(tmp_path):
    depot = tmp_path / "depot"
    depot.mkdir()
    (depot / "mod.py").write_text("x = 1\n", encoding="utf-8")
    assert not (depot / ".git").exists()
    assert sg.ensure_git_repo(depot) is True
    assert (depot / ".git").is_dir() and _nb_commits(depot) == 1
    assert sg.ensure_git_repo(depot) is False
    assert _nb_commits(depot) == 1  # un dépôt existant n'est pas réécrit


def test_local_sans_git_est_copie_avant_init_et_original_intact(tmp_path):
    """Le commit initial doit se faire dans data/inputs/<nom>/, jamais chez l'utilisateur."""
    original = tmp_path / "depot-utilisateur"
    (original / "pkg").mkdir(parents=True)
    (original / "pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (original / "note.txt").write_text("à ne pas modifier\n", encoding="utf-8")
    avant = _signature(original)
    assert avant[1] is False  # pas de .git au départ

    inputs = tmp_path / "inputs"
    copie = sg.resolve_repo(path=original, dest_root=inputs)

    assert copie == inputs / original.name
    assert copie != original.resolve()
    assert (copie / "pkg" / "mod.py").read_text(encoding="utf-8") == "x = 1\n"
    assert (copie / ".git").is_dir() and _nb_commits(copie) == 1
    assert _signature(original) == avant  # hash de tous les fichiers identiques
    assert not (original / ".git").exists()  # aucune écriture Git dans l'original


def test_local_deja_git_reste_intact(tmp_path):
    original = tmp_path / "depot-git"
    original.mkdir()
    (original / "mod.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=original, check=True)
    avant = _signature(original)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    assert sg.resolve_repo(path=original, dest_root=inputs) == original.resolve()
    assert _signature(original) == avant
    assert list(inputs.iterdir()) == []  # aucune copie inutile


def test_resolve_repo_refuse_entrees_invalides(tmp_path):
    dossier = tmp_path / "depot"
    dossier.mkdir()
    (dossier / "mod.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(sg.GitHubInputError):
        sg.resolve_repo(path=tmp_path / "absent")
    with pytest.raises(sg.GitHubInputError, match="vide"):
        sg.resolve_repo(path="   ")
    with pytest.raises(sg.GitHubInputError):
        sg.resolve_repo()
    with pytest.raises(sg.GitHubInputError):
        sg.resolve_repo(path=dossier, url="https://github.com/a/b")
    with pytest.raises(sg.GitHubInputError, match="contenir la copie"):
        sg.resolve_repo(path=tmp_path, dest_root=tmp_path / "inputs")


def test_resolve_repo_github_rend_un_dossier_local(tmp_path):
    repo = sg.resolve_repo(
        url="https://github.com/a/b", dest_root=tmp_path, clone_fn=_fake_clone
    )
    assert repo.is_dir() and repo == tmp_path / "a-b"
    assert (repo / ".git").is_dir()


def test_environnement_git_sans_askpass_ni_ssh(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "jeton")
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/ssh")
    env = sg._git_env()
    assert "GITHUB_TOKEN" in env  # simple variable d'environnement, jamais mise dans l'URL
    assert "SSH_AUTH_SOCK" not in env
