"""Deux entrées (dossier local / lien GitHub) dans l'interface et la ligne de commande.

Aucun réseau, Podman ni LLM : clone et pipeline sont injectés. Le faux client du dernier test
pilote ``run_case`` localement pour vérifier patch puis remise à zéro sans historique initial.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from autodebug.pipeline import run_case
from autodebug.sandbox import Edit, LocalSandbox
from autodebug.ui import system
from autodebug_entree import cli
from autodebug_entree import source_github as sg
from autodebug_entree.ui_app import create_app
from autodebug_entree.ui_runs import EntryRunManager

TOY = Path(__file__).parent / "fixtures" / "toybugs" / "bug_pagination"


class FakeClient:
    def generate(self, *args, **kwargs):
        raise AssertionError("le faux client ne doit pas être appelé par ces tests")


class Scripted:
    """LLM scripté : réponses fixées par nœud (aucun serveur)."""

    def __init__(self) -> None:
        self.scripts = {
            "reproduce": [
                {
                    "file": "tests/test_repro_page.py",
                    "code": (
                        "from pkg.pagination import paginate\n\n\n"
                        "def test_premiere_page_complete():\n"
                        "    assert paginate(list(range(10)), 5, 1) == [0, 1, 2, 3, 4]\n"
                    ),
                }
            ],
            "judge_repro": [{"coherent": True, "raison": "il manque le dernier élément"}],
            "explain": [
                {
                    "cause": "La borne de fin est décalée de un.",
                    "file": "pkg/pagination.py",
                    "symbol": "paginate",
                    "line": 9,
                    "evidence": [{"file": "pkg/pagination.py", "line": 9, "note": "end - 1"}],
                }
            ],
            "generate_patches": [
                {
                    "edits": [
                        {
                            "file": "pkg/pagination.py",
                            "search": "    end = page * page_size - 1\n",
                            "replace": "    end = page * page_size\n",
                        }
                    ]
                },
                {
                    "edits": [
                        {
                            "file": "pkg/pagination.py",
                            "search": "    start = (page - 1) * page_size\n",
                            "replace": "    start = (page - 1) * page_size + 1\n",
                        }
                    ]
                },
            ],
        }

    def generate(self, node, model, variables=None, **_):
        return model(**self.scripts[node].pop(0))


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


def _signature(root: Path) -> dict[str, str]:
    """Hash de tous les fichiers d'un dossier utilisateur, hors tout éventuel .git."""
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


# ---------- interface ----------


def test_formulaire_propose_les_deux_entrees(tmp_path, monkeypatch):
    _online(monkeypatch)
    client = TestClient(
        create_app(manager=EntryRunManager(root=tmp_path / "runs")), base_url="http://127.0.0.1"
    )
    html = client.get("/").text
    assert 'name="source" value="local"' in html
    assert 'name="source" value="github"' in html
    assert 'name="path"' in html and 'name="url"' in html and 'name="ref"' in html
    assert "Description du bug" in html
    assert "/entree-static/js/entree.js" in html  # script hors du périmètre gelé


def test_create_app_apres_remplacement_par_cmd_ui(tmp_path, monkeypatch):
    """``cmd_ui`` remplace ``app_gel.create_app`` par la fabrique d'entrée : elle ne doit pas
    s'appeler elle-même (RecursionError constatée en démonstration le 09/12/2026)."""
    from autodebug.ui import app as app_gel

    _online(monkeypatch)
    monkeypatch.setattr(app_gel, "create_app", create_app)
    client = TestClient(
        app_gel.create_app(manager=EntryRunManager(root=tmp_path / "runs")),
        base_url="http://127.0.0.1",
    )
    assert 'name="source" value="github"' in client.get("/").text


def test_source_locale_passe_la_copie_de_travail_au_pipeline(tmp_path, monkeypatch):
    _online(monkeypatch)
    original = _depot(tmp_path)
    avant = _signature(original)
    inputs = tmp_path / "inputs"
    mgr = EntryRunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr, inputs_dir=inputs), base_url="http://127.0.0.1")
    response = client.post(
        "/analyse",
        data={"source": "local", "path": str(original), "issue": "description du bug"},
    )
    run_id = response.headers["HX-Redirect"].rsplit("/", 1)[1]
    run = mgr.runs[run_id]
    meta = json.loads((run.dir / "meta.json").read_text(encoding="utf-8"))
    copie = inputs / original.name
    assert meta["source"] == "local"
    assert (run.dir / "issue.txt").read_text(encoding="utf-8") == "description du bug"
    assert meta["repo"] == str(copie.resolve())
    assert (copie / ".git").is_dir()  # historique créé sur la copie
    assert _signature(original) == avant and not (original / ".git").exists()
    run.thread.join(timeout=5)


def test_source_github_clone_puis_dossier_local(tmp_path, monkeypatch):
    _online(monkeypatch)
    repo = _depot(tmp_path)
    calls = []

    def faux_clone(url, ref=None, dest_root=None):
        calls.append((url, ref))
        return sg.CloneResult(repo, "a", "b", url, ref, 10, "abcdef1")

    monkeypatch.setattr(sg, "clone", faux_clone)
    mgr = EntryRunManager(root=tmp_path / "runs", worker=_fake_worker)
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
    mgr = EntryRunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1")
    response = client.post(
        "/analyse", data={"source": "github", "url": "http://evil.test/a/b", "issue": "x"}
    )
    assert "https://github.com" in response.text and not mgr.runs


def test_option_toy_reste_identique(tmp_path, monkeypatch):
    """Le mode jouet n'appelle ni le clone ni le résolveur de la couche d'entrée."""
    _online(monkeypatch)

    def interdit(*a, **k):
        raise AssertionError("le mode jouet ne doit pas résoudre d'URL")

    monkeypatch.setattr(sg, "clone", interdit)
    monkeypatch.setattr(sg, "resolve_repo", interdit)
    mgr = EntryRunManager(root=tmp_path / "runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1")
    response = client.post("/analyse", data={"case": "bug_pagination", "issue": "issue jouet"})
    run_id = response.headers["HX-Redirect"].rsplit("/", 1)[1]
    meta = (mgr.root / run_id / "meta.json").read_text(encoding="utf-8")
    assert '"source": "toy"' in meta and '"case": "bug_pagination"' in meta
    mgr.runs[run_id].thread.join(timeout=5)


# ---------- ligne de commande ----------


def test_options_exclusives():
    parser = cli.build_run_parser()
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


def test_commandes_historiques_deleguees(monkeypatch):
    from autodebug import cli as cli_gel

    calls = []
    monkeypatch.setattr(cli_gel, "main", lambda argv: calls.append(argv) or 0)
    assert cli.main(["index", "."]) == 0
    assert calls == [["index", "."]]


def test_cli_repo_path_copie_avant_faux_client(tmp_path):
    original = _depot(tmp_path)
    avant = _signature(original)
    inputs = tmp_path / "inputs"
    args = cli.build_run_parser().parse_args(
        ["run", "--repo-path", str(original), "--issue", "description du bug"]
    )
    seen = {}

    def runner(case_dir, client, *, repo, issue_file):
        assert isinstance(client, FakeClient)
        seen["repo"] = repo
        seen["issue"] = issue_file.read_text(encoding="utf-8")
        return {"status": "termine"}, None

    assert cli.cmd_run(args, client=FakeClient(), runner=runner, dest_root=inputs) == 0
    copie = inputs / original.name
    assert seen == {"repo": copie.resolve(), "issue": "description du bug"}
    assert (copie / ".git").is_dir()
    assert _signature(original) == avant and not (original / ".git").exists()


def test_cli_repo_url_avec_faux_client(tmp_path, monkeypatch):
    repo = _depot(tmp_path)
    calls = []

    def faux_clone(url, ref=None, dest_root=None, clone_fn=None, git_fn=None):
        calls.append((url, ref))
        return sg.CloneResult(repo, "a", "b", url, ref, 10, None)

    monkeypatch.setattr(sg, "clone", faux_clone)
    args = cli.build_run_parser().parse_args(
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
    args = cli.build_run_parser().parse_args(
        ["run", "--repo-url", "https://gitlab.com/a/b", "--issue", "bug"]
    )
    assert cli.cmd_run(args, client=FakeClient(), runner=lambda *a, **k: None) == 2


def test_cli_ecrit_le_rapport_markdown(tmp_path):
    repo = _depot(tmp_path)
    out = tmp_path / "rapport.md"
    args = cli.build_run_parser().parse_args(
        ["run", "--repo-path", str(repo), "--issue", "bug", "--out", str(out)]
    )
    steps = SimpleNamespace(timings=SimpleNamespace(per_step={}, calls={}))

    def runner(*a, **k):
        return {"status": "termine", "log": [], "candidates": []}, steps

    assert cli.cmd_run(args, client=FakeClient(), runner=runner, dest_root=tmp_path / "inputs") == 0
    assert out.read_text(encoding="utf-8").startswith("# Rapport — depot-local")


# ---------- patch puis remise à zéro, faux client, sans .git initial ----------


def test_faux_client_applique_un_patch_puis_remet_a_zero(tmp_path):
    original = tmp_path / "depot-sans-historique"
    shutil.copytree(TOY / "repo", original)
    avant = _signature(original)
    assert not (original / ".git").exists()
    repo = sg.resolve_repo(
        path=original, dest_root=tmp_path / "inputs"
    )  # copie de travail, pas l'original
    assert repo != original.resolve()
    source = repo / "pkg" / "pagination.py"
    contenu_original = source.read_text(encoding="utf-8")

    cas = tmp_path / "cas"
    cas.mkdir()
    issue = cas / "issue.txt"
    issue.write_text((TOY / "issue.txt").read_text(encoding="utf-8"), encoding="utf-8")
    final, _ = run_case(cas, Scripted(), repo=repo, issue_file=issue)
    assert final["status"] == "termine"
    assert final["selected"] == "greedy-t0"
    assert source.read_text(encoding="utf-8") == contenu_original  # copie source intacte

    with LocalSandbox(repo) as sbx:
        avant_patch = sbx.read("pkg/pagination.py")
        sbx.write("tests/test_repro_tmp.py", "x = 1\n")
        sbx.apply(
            [
                Edit(
                    file="pkg/pagination.py",
                    search="    end = page * page_size - 1\n",
                    replace="    end = page * page_size\n",
                )
            ]
        )
        assert sbx.read("pkg/pagination.py") != avant_patch  # patch appliqué
        sbx.reset(keep=["tests/test_repro_tmp.py"])
        assert sbx.read("pkg/pagination.py") == avant_patch  # remise à zéro
        assert sbx.read("tests/test_repro_tmp.py") == "x = 1\n"  # test de repro conservé

    assert _signature(original) == avant and not (original / ".git").exists()
