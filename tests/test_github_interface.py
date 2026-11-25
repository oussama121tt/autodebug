"""Deux entrées (dossier local / lien GitHub) dans l'interface et la ligne de commande.

Aucun réseau, Podman ni LLM : clone et pipeline sont injectés.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from autodebug import cli
from autodebug import source_github as sg
from autodebug.ui import runs, system
from autodebug.ui.app import create_app


class FakeClient:
    def generate(self, *args, **kwargs):
        raise AssertionError("le faux client ne doit pas être appelé par ces tests")


def _depot(tmp_path: Path) -> Path:
    repo = tmp_path / "depot-local"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    return repo


def _online(monkeypatch):
    monkeypatch.setattr(
        system, "probe_llama", lambda *a, **k: system.Probe(True, "en ligne", {"model": "m.gguf"})
    )


def _fake_worker(run, repo, model, emitter):
    emitter("log", text=f"repo={repo}")
    emitter("run_end", status="termine")


# ---------- interface ----------


def test_formulaire_propose_les_deux_entrees(tmp_path, monkeypatch):
    _online(monkeypatch)
    client = TestClient(
        create_app(manager=runs.RunManager(root=tmp_path / "runs")), base_url="http://127.0.0.1"
    )
    html = client.get("/").text
    assert 'name="source" value="local"' in html
    assert 'name="source" value="github"' in html
    assert 'name="path"' in html and 'name="url"' in html and 'name="ref"' in html
    assert "Description du bug" in html


def test_source_locale_passe_le_dossier_au_pipeline(tmp_path, monkeypatch):
    _online(monkeypatch)
    repo = _depot(tmp_path)
    mgr = runs.RunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1")
    response = client.post(
        "/analyse",
        data={"source": "local", "path": str(repo), "issue": "description du bug"},
    )
    run_id = response.headers["HX-Redirect"].rsplit("/", 1)[1]
    run = mgr.runs[run_id]
    meta = json.loads((run.dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "local"
    assert (run.dir / "issue.txt").read_text(encoding="utf-8") == "description du bug"
    assert meta["repo"] == str(repo.resolve())
    run.thread.join(timeout=5)


def test_source_github_clone_puis_dossier_local(tmp_path, monkeypatch):
    _online(monkeypatch)
    repo = _depot(tmp_path)
    calls = []

    def faux_clone(url, ref=None):
        calls.append((url, ref))
        return sg.CloneResult(repo, "a", "b", url, ref, 10, "abcdef1")

    monkeypatch.setattr(sg, "clone", faux_clone)
    mgr = runs.RunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1")
    response = client.post(
        "/analyse",
        data={
            "source": "github",
            "url": "https://github.com/a/b",
            "ref": "v1.2.3",
            "issue": "bug venant de GitHub",
        },
    )
    assert calls == [("https://github.com/a/b", "v1.2.3")]
    run_id = response.headers["HX-Redirect"].rsplit("/", 1)[1]
    meta = (mgr.root / run_id / "meta.json").read_text(encoding="utf-8")
    assert '"source": "github"' in meta and '"ref": "v1.2.3"' in meta
    mgr.runs[run_id].thread.join(timeout=5)


def test_github_url_invalide_sans_lancement(tmp_path, monkeypatch):
    _online(monkeypatch)
    mgr = runs.RunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1")
    response = client.post(
        "/analyse", data={"source": "github", "url": "http://evil.test/a/b", "issue": "x"}
    )
    assert "https://github.com" in response.text and not mgr.runs


def test_option_toy_reste_identique(tmp_path, monkeypatch):
    """L'option (a) historique n'appelle ni le clone ni le résolveur."""
    _online(monkeypatch)

    def interdit(*a, **k):
        raise AssertionError("le mode jouet ne doit pas résoudre d'URL")

    monkeypatch.setattr(sg, "clone", interdit)
    monkeypatch.setattr(sg, "resolve_repo", interdit)
    mgr = runs.RunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1")
    response = client.post("/analyse", data={"case": "bug_pagination", "issue": "issue jouet"})
    run_id = response.headers["HX-Redirect"].rsplit("/", 1)[1]
    meta = (mgr.root / run_id / "meta.json").read_text(encoding="utf-8")
    assert '"source": "toy"' in meta and '"case": "bug_pagination"' in meta
    mgr.runs[run_id].thread.join(timeout=5)


# ---------- ligne de commande ----------


def test_options_exclusives():
    parser = cli.build_parser()
    args = parser.parse_args(["run", "--repo-path", ".", "--issue", "x"])
    assert args.repo_path == "." and args.repo_url is None
    args = parser.parse_args(
        ["run", "--repo-url", "https://github.com/a/b", "--ref", "main", "--issue", "x"]
    )
    assert args.ref == "main" and args.repo_path is None
    with pytest.raises(SystemExit):
        parser.parse_args(
            ["run", "--repo-path", ".", "--repo-url", "https://github.com/a/b", "--issue", "x"]
        )
    with pytest.raises(SystemExit):
        parser.parse_args(["run", "--issue", "x"])


def test_cli_repo_path_avec_faux_client(tmp_path):
    repo = _depot(tmp_path)
    args = cli.build_parser().parse_args(
        ["run", "--repo-path", str(repo), "--issue", "description du bug"]
    )
    seen = {}

    def runner(case_dir, client, *, repo, issue_file):
        assert isinstance(client, FakeClient)
        seen["repo"] = repo
        seen["issue"] = issue_file.read_text(encoding="utf-8")
        return {"status": "termine"}, None

    assert cli.cmd_run(args, client=FakeClient(), runner=runner) == 0
    assert seen == {"repo": repo.resolve(), "issue": "description du bug"}


def test_cli_repo_url_avec_faux_client(tmp_path, monkeypatch):
    repo = _depot(tmp_path)
    calls = []

    def faux_clone(url, ref=None, dest_root=None, clone_fn=None, git_fn=None):
        calls.append((url, ref))
        return sg.CloneResult(repo, "a", "b", url, ref, 10, None)

    monkeypatch.setattr(sg, "clone", faux_clone)
    args = cli.build_parser().parse_args(
        ["run", "--repo-url", "https://github.com/a/b", "--ref", "main", "--issue", "bug"]
    )
    seen = {}

    def runner(case_dir, client, *, repo, issue_file):
        seen["repo"] = repo
        return {"status": "termine"}, None

    assert cli.cmd_run(args, client=FakeClient(), runner=runner) == 0
    assert calls == [("https://github.com/a/b", "main")]
    assert seen["repo"] == repo


def test_cli_refuse_url_invalide_avant_clone(tmp_path):
    args = cli.build_parser().parse_args(
        ["run", "--repo-url", "https://gitlab.com/a/b", "--issue", "bug"]
    )
    assert cli.cmd_run(args, client=FakeClient(), runner=lambda *a, **k: None) == 2


def test_cli_ecrit_le_rapport_markdown(tmp_path):
    repo = _depot(tmp_path)
    out = tmp_path / "rapport.md"
    args = cli.build_parser().parse_args(
        ["run", "--repo-path", str(repo), "--issue", "bug", "--out", str(out)]
    )
    steps = SimpleNamespace(timings=SimpleNamespace(per_step={}, calls={}))

    def runner(*a, **k):
        return {"status": "termine", "log": [], "candidates": []}, steps

    assert cli.cmd_run(args, client=FakeClient(), runner=runner) == 0
    assert out.read_text(encoding="utf-8").startswith("# Rapport — depot-local")
