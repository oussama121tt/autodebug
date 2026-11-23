"""U2 : émetteur d'événements du pipeline, Analyse en direct, Rapport final, anti-fuite."""

from __future__ import annotations

import builtins
import json
import pathlib
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from autodebug.events import EventEmitter, read_events, sanitize
from autodebug.localize import RRF_K
from autodebug.pipeline import SELECT_RULE, run_case
from autodebug.ui import runs, system
from autodebug.ui.app import create_app

TOY = Path(__file__).parent / "fixtures" / "toybugs" / "bug_pagination"

REPRO_CODE = (
    "from pkg.pagination import paginate\n\n\n"
    "def test_premiere_page_complete():\n"
    "    assert paginate(list(range(10)), 5, 1) == [0, 1, 2, 3, 4]\n"
)


class Scripted:
    """LLM scripté : réponses fixées par nœud (aucun serveur)."""

    def __init__(self) -> None:
        self.scripts = {
            "reproduce": [{"file": "tests/test_repro_page.py", "code": REPRO_CODE}],
            "judge_repro": [{"coherent": True, "raison": "il manque le dernier élément"}],
            "explain": [
                {
                    "cause": "La borne de fin est décalée de un : end exclut un élément de trop.",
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


@pytest.fixture(scope="module")
def pipeline_run(tmp_path_factory):
    """Une analyse complète du bug jouet, journalisée, plus la même sans émetteur."""
    out = tmp_path_factory.mktemp("run")
    emitter = EventEmitter(out / "events.jsonl")
    emitter("run_start", source="toy", case="bug_pagination", model="scripté", issue="issue")
    final, _ = run_case(TOY, Scripted(), emitter=emitter)
    emitter("run_end", status=final["status"], statut_patch=final["statut_patch"])
    final_plain, _ = run_case(TOY, Scripted())
    return out, final, final_plain


# ---------- émetteur ----------


def test_pipeline_emet_toutes_les_etapes(pipeline_run):
    out, final, _ = pipeline_run
    events = read_events(out / "events.jsonl")
    kinds = [e["kind"] for e in events]
    for kind in ("repro_attempt", "repro_result", "localize_result", "explain_result"):
        assert kind in kinds
    assert kinds.count("validation") == 2 and "select" in kinds
    started = [e["step"] for e in events if e["kind"] == "step_start"]
    assert started[:3] == ["ingest", "index", "reproduce"]
    assert {"localize", "explain", "generate_patches", "validate"} <= set(started)
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert final["selected"] == "greedy-t0"


def test_emetteur_ne_change_pas_le_resultat(pipeline_run):
    _, final, plain = pipeline_run
    for key in ("status", "selected", "statut_patch", "repro_ok", "candidates", "validations"):
        assert final[key] == plain[key], key


def test_signaux_somment_au_score_fusionne(pipeline_run):
    out, _, _ = pipeline_run
    loc = next(e for e in read_events(out / "events.jsonl") if e["kind"] == "localize_result")
    assert loc["candidates"] and loc["sbfl"] is True
    for c in loc["candidates"]:
        total = sum(s["contrib"] for s in c["signals"].values())
        assert abs(total - c["score"]) < 1e-5
        for s in c["signals"].values():
            assert s["contrib"] == (round(1 / (RRF_K + s["rank"]), 6) if s["rank"] else 0.0)
    assert loc["candidates"][0]["symbol"] == "paginate"


def test_etat_replie_pour_l_affichage(pipeline_run):
    out, _, _ = pipeline_run
    st = runs.load_state(out)
    assert st["status"] == "termine" and st["verdict"] == "VÉRIFIÉ"
    assert all(s["state"] == "done" for s in st["steps"].values())
    assert st["repro_ok"] and st["repro_attempts"][0]["code"] == REPRO_CODE
    sel = [p for p in st["patches"] if p["selected"]]
    assert [p["name"] for p in sel] == ["greedy-t0"]
    assert "+    end = page * page_size" in sel[0]["edits"][0]["diff"]
    other = next(p for p in st["patches"] if not p["selected"])
    assert other["validation"]["passes_repro"] is False
    assert st["select_reason"] == SELECT_RULE


def test_sanitize_retire_les_champs_du_harnais():
    data = {
        "ok": 1,
        "Test_Patch": "x",
        "nested": [{"FAIL_TO_PASS": ["t"], "keep": 2}],
        "patch": "p",
    }
    assert sanitize(data) == {"ok": 1, "nested": [{"keep": 2}]}


def test_emetteur_annule_leve_au_prochain_evenement(tmp_path):
    from autodebug.events import AnalysisCancelled

    em = EventEmitter(tmp_path / "e.jsonl")
    em("log", text="a")
    em.cancel.set()
    with pytest.raises(AnalysisCancelled):
        em("log", text="b")
    em("run_end", status="arrete")  # la fin reste toujours émise
    assert [e["kind"] for e in read_events(tmp_path / "e.jsonl")] == ["log", "run_end"]


# ---------- interface ----------


@pytest.fixture
def ui(tmp_path, monkeypatch, pipeline_run):
    """Interface avec un dossier d'analyses temporaire contenant l'analyse ci-dessus."""
    out, _, _ = pipeline_run
    root = tmp_path / "ui_runs"
    run_id = "20261122-120000-bug_pagination"
    (root / run_id).mkdir(parents=True)
    (root / run_id / "events.jsonl").write_bytes((out / "events.jsonl").read_bytes())
    online = system.Probe(True, "en ligne", {"model": "Qwen3.5-9B-Q4_K_M.gguf", "n_ctx": 32768})
    monkeypatch.setattr(system, "probe_llama", lambda *a, **k: online)
    monkeypatch.setattr(system, "probe_podman", lambda: system.Probe(True, "ok", {"name": "m"}))
    mgr = runs.RunManager(root=root)
    return TestClient(create_app(manager=mgr), base_url="http://127.0.0.1:8765"), mgr, run_id


def test_pages_d_analyse(ui):
    client, _, run_id = ui
    html = client.get(f"/analyse/{run_id}").text
    for text in ("Reproduire le bug", "Localiser le code fautif", "greedy-t0", "Retenu", "rang 1"):
        assert text in html, text
    assert 'data-live="non"' in html and "Rapport final" in html
    assert 'class="timeline"' in html and 'aria-label="Étapes de l&#39;analyse"' in html
    vue = client.get(f"/analyse/{run_id}/vue")
    assert vue.status_code == 200 and 'id="run-view"' in vue.text
    assert client.get("/analyse/inconnue-xyz").status_code == 200  # page « introuvable »
    assert client.get("/analyse/../../etc").status_code == 404


def test_rapport_et_telechargements(ui):
    client, _, run_id = ui
    html = client.get(f"/analyse/{run_id}/rapport").text
    assert "VÉRIFIÉ" in html and "Bug prouvé" in html and "pkg/pagination.py:9" in html
    md = client.get(f"/analyse/{run_id}/rapport.md")
    assert "attachment" in md.headers["content-disposition"]
    assert "**Verdict : VÉRIFIÉ**" in md.text and "```diff" in md.text
    data = client.get(f"/analyse/{run_id}/rapport.json").json()
    assert data["verdict"] == "VÉRIFIÉ" and data["bug_prouve"] is True
    assert data["patch_retenu"]["name"] == "greedy-t0"


def test_flux_sse_rejoue_puis_se_termine(ui):
    client, _, run_id = ui
    with client.stream("GET", f"/analyse/{run_id}/flux?depuis=0") as resp:
        assert resp.headers["content-type"].startswith("text/event-stream")
        body = "".join(resp.iter_text())
    assert body.count("\ndata: ") + body.startswith("data: ") >= 10
    assert "event: fin" in body
    first = json.loads(body.split("data: ", 1)[1].split("\n", 1)[0])
    assert first["seq"] == 1 and first["kind"] == "run_start"


def test_nouvelle_analyse_liste_les_bugs_jouets(ui):
    client, _, _ = ui
    html = client.get("/").text
    for case in ("bug_pagination", "bug_none_name", "bug_units_kib"):
        assert f'value="{case}"' in html
    assert "La dernière ligne de chaque page disparaît" in html
    assert "Tâche de tuning.txt" in html and "bientôt" in html


# ---------- anti-fuite ----------


def test_l_interface_n_ouvre_jamais_l_oracle(ui, monkeypatch):
    client, _, run_id = ui
    opened: list[str] = []
    real_open, real_path_open = builtins.open, pathlib.Path.open

    def spy_open(file, *a, **k):
        opened.append(str(file))
        return real_open(file, *a, **k)

    def spy_path_open(self, *a, **k):
        opened.append(str(self))
        return real_path_open(self, *a, **k)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(pathlib.Path, "open", spy_path_open)
    for url in ("/", f"/analyse/{run_id}", f"/analyse/{run_id}/vue", f"/analyse/{run_id}/rapport"):
        assert client.get(url).status_code == 200
    client.get(f"/analyse/{run_id}/rapport.json")
    assert opened, "l'espion n'a rien vu"
    assert not [p for p in opened if "oracle" in p.replace("\\", "/").split("/")]
    reference = (TOY / "oracle" / "reference.patch").read_text(encoding="utf-8")
    assert reference.strip()  # l'oracle existe bien, il n'est simplement jamais lu par l'interface


def test_les_champs_du_harnais_ne_s_affichent_jamais(tmp_path, monkeypatch):
    root = tmp_path / "ui_runs"
    run_id = "20261122-130000-fuite"
    em = EventEmitter(root / run_id / "events.jsonl")
    secret = "SECRET-DU-HARNAIS-7f3a"
    em("run_start", source="swe", case="t", model="m", issue="i", test_patch=secret)
    em("log", text="ok", FAIL_TO_PASS=[secret], PASS_TO_PASS=[secret], patch=secret)
    em("run_end", status="termine")
    assert secret not in (root / run_id / "events.jsonl").read_text(encoding="utf-8")
    client = TestClient(create_app(manager=runs.RunManager(root=root)), base_url="http://127.0.0.1")
    for url in (
        f"/analyse/{run_id}",
        f"/analyse/{run_id}/rapport",
        f"/analyse/{run_id}/rapport.json",
    ):
        assert secret not in client.get(url).text


# ---------- lancement et arrêt ----------


def _fake_worker(run, case_dir, model, emitter):
    from autodebug.events import AnalysisCancelled

    try:
        for i in range(400):
            emitter("log", text=f"tic {i}")
            time.sleep(0.01)
        emitter("run_end", status="termine")
    except AnalysisCancelled:
        emitter("run_end", status="arrete")


def test_lancer_suivre_arreter(tmp_path, monkeypatch):
    online = system.Probe(True, "en ligne", {"model": "Qwen3.5-9B-Q4_K_M.gguf"})
    monkeypatch.setattr(system, "probe_llama", lambda *a, **k: online)
    mgr = runs.RunManager(root=tmp_path / "ui_runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1:8765")
    r = client.post("/analyse", data={"case": "bug_pagination", "issue": "texte modifié"})
    run_id = r.headers["HX-Redirect"].rsplit("/", 1)[1]
    run = mgr.runs[run_id]
    assert (run.dir / "issue.txt").read_text(encoding="utf-8") == "texte modifié"
    meta = read_events(run.events_path)[0]
    assert meta["kind"] == "run_start" and meta["model"] == "qwen3.5-9b"
    # une seule analyse à la fois
    r2 = client.post("/analyse", data={"case": "bug_pagination", "issue": "x"})
    assert "déjà en cours" in r2.text
    assert client.get("/analyse", follow_redirects=False).headers["location"].endswith(run_id)
    assert "Arrêt demandé" in client.post(f"/analyse/{run_id}/arreter").text
    run.thread.join(timeout=10)
    assert read_events(run.events_path)[-1] == {
        **read_events(run.events_path)[-1],
        "status": "arrete",
    }


def test_lancement_refuse_sans_llm_ou_cas_inconnu(tmp_path, monkeypatch):
    monkeypatch.setattr(system, "probe_llama", lambda *a, **k: system.Probe(False, "hors ligne"))
    mgr = runs.RunManager(root=tmp_path / "ui_runs", worker=_fake_worker)
    client = TestClient(create_app(manager=mgr), base_url="http://127.0.0.1:8765")
    assert (
        "llama-server ne répond pas"
        in client.post("/analyse", data={"case": "bug_pagination"}).text
    )
    online = system.Probe(True, "en ligne", {"model": "m.gguf"})
    monkeypatch.setattr(system, "probe_llama", lambda *a, **k: online)
    r = client.post("/analyse", data={"case": "../oracle", "issue": "x"})
    assert "cas jouet inconnu" in r.text and not mgr.runs


def test_id_d_analyse_refuse_les_chemins(tmp_path):
    (tmp_path / "ok-1").mkdir()
    assert runs.run_dir("ok-1", tmp_path) == tmp_path / "ok-1"
    for bad in ("../x", "a/b", "A", "", "..", "x y"):
        assert runs.run_dir(bad, tmp_path) is None


def test_thread_safe_un_seul_lancement(tmp_path):
    mgr = runs.RunManager(root=tmp_path, worker=_fake_worker)
    results: list = []

    def go():
        results.append(mgr.start_toy("bug_pagination", "x", "m")[0])

    threads = [threading.Thread(target=go) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    started = [r for r in results if r is not None]
    assert len(started) == 1
    mgr.stop(started[0].id)
    started[0].thread.join(timeout=10)


# ---------- F0 : finitions de l'écran d'analyse ----------


def _events(*specs):
    """Événements synthétiques : (kind, données)."""
    out = []
    for i, (kind, data) in enumerate(specs, start=1):
        out.append({"seq": i, "ts": f"2026-11-23T10:00:{i:02d}.000", "kind": kind, **data})
    return out


def test_expected_obtained_lit_l_assertion():
    from autodebug.ui.runs import expected_obtained

    out = "E   assert [0, 1, 2, 3] == [0, 1, 2, 3, 4]\nE   Right contains one more item: 4"
    assert expected_obtained(out) == {"obtenu": "[0, 1, 2, 3]", "attendu": "[0, 1, 2, 3, 4]"}
    assert expected_obtained("1 failed") is None and expected_obtained("") is None


def test_scores_relatifs_et_plages_de_lignes(pipeline_run):
    out, _, _ = pipeline_run
    st = runs.load_state(out)
    cands = st["candidates"]
    assert cands[0]["rel"] == 100
    assert cands[1]["rel"] == round(100 * cands[1]["score"] / cands[0]["score"])
    assert all(c["end_line"] >= c["line"] for c in cands)
    lo, hi = st["cause_range"]
    assert lo <= st["cause"]["line"] <= hi  # la ligne fautive est dans la fonction désignée


def test_patchs_identiques_regroupes():
    edit = {"file": "a.py", "search": "x", "replace": "y", "diff": "+y"}
    val = {"applied": True, "passes_repro": True, "passes_regression": True, "tests": []}
    evs = _events(
        ("run_start", {"source": "toy", "case": "c", "model": "m", "issue": "i"}),
        (
            "patches",
            {
                "round": 1,
                "patches": [
                    {"name": "greedy-t0", "edits": [edit]},
                    {"name": "sample-t0", "edits": [edit]},
                    {"name": "sample-t1", "edits": [{**edit, "replace": "z"}]},
                ],
            },
        ),
        ("validation", {"name": "greedy-t0", **val}),
        ("validation", {"name": "sample-t0", **val}),
        (
            "select",
            {"selected": "sample-t0", "reason": "r", "statut_patch": "vérifié par reproduction"},
        ),
        ("run_end", {"status": "termine"}),
    )
    st = runs.fold(evs)
    groups = st["patch_groups"]
    assert [g["letter"] for g in groups] == ["A", "B"]
    assert [m["name"] for m in groups[0]["members"]] == ["greedy-t0", "sample-t0"]
    assert groups[0]["selected"] and not groups[1]["selected"]
    assert groups[0]["members"][0]["label"] == "glouton"
    assert st["total_seconds"] == 5.0  # 10:00:01 -> 10:00:06


def test_etat_arret_demande():
    evs = _events(
        ("run_start", {"source": "toy", "case": "c", "model": "m", "issue": "i"}),
        ("step_start", {"step": "reproduce"}),
        ("stop_requested", {}),
    )
    assert runs.fold(evs)["stopping"] is True
    assert (
        runs.fold(
            [*evs, {"seq": 9, "ts": "2026-11-23T10:00:09", "kind": "run_end", "status": "arrete"}]
        )["stopping"]
        is False
    )


def test_arret_emet_arret_demande_puis_fin(tmp_path, monkeypatch):
    mgr = runs.RunManager(root=tmp_path / "ui_runs", worker=_fake_worker)
    run, _ = mgr.start_toy("bug_pagination", "x", "m")
    assert mgr.stop(run.id)
    run.thread.join(timeout=10)
    kinds = [e["kind"] for e in read_events(run.events_path)]
    assert "stop_requested" in kinds and kinds[-1] == "run_end"
    assert kinds.index("stop_requested") < kinds.index("run_end")


def test_preuve_de_la_correction(pipeline_run):
    out, _, _ = pipeline_run
    st = runs.load_state(out)
    pf = st["proof"]
    assert pf and pf["apres_ok"] and pf["regression_ok"]
    assert pf["avant"] and "attendu" in pf["avant"]
    assert "passed" in pf["apres_sortie"]  # sortie pytest réelle après le patch
    md = runs.report_markdown(st, "x")
    assert "## Preuve de la correction" in md and "Durée totale" in md
    assert runs.report_json(st, "x")["preuve_de_la_correction"]["apres_ok"] is True


def test_pages_affichent_les_finitions(ui):
    client, _, run_id = ui
    html = client.get(f"/analyse/{run_id}").text
    for text in (
        "Preuve de la correction",
        "Score relatif",
        "Obtenu",
        "Attendu",
        "durée totale",
        "Candidat A",
        "patch(s) distinct(s)",
    ):
        assert text in html, text
    assert "Preuve de la correction" in client.get(f"/analyse/{run_id}/rapport").text
