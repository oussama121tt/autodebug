"""Interface graphique (U1) : routes, écoute locale, ressources hors ligne, contrastes."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from autodebug.cli import main as cli_main
from autodebug.ui import contrast, system
from autodebug.ui.app import NAV, UI_DIR, create_app
from autodebug.ui.server import HostRefused, check_host

FAKE = {
    "llm": system.Probe(False, "llama-server hors ligne", {"speed": None}),
    "gpu": system.Probe(
        True,
        "GPU test",
        {
            "name": "GPU test",
            "vram_used": 100.0,
            "vram_total": 8000.0,
            "vram_pct": 1,
            "util": None,
            "temp": 40.0,
            "driver": "1.0",
        },
    ),
    "podman": system.Probe(False, "podman introuvable"),
    "disk": system.Probe(
        True,
        "100 Go libres",
        {"path": "X:/data", "drive": "X:\\", "free_gb": 100, "total_gb": 500, "used_pct": 80},
    ),
}


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setattr(system, "collect", lambda: FAKE)
    return TestClient(create_app(), base_url="http://127.0.0.1:8765")


# ---------- routes ----------


@pytest.mark.parametrize("path", [p for p, *_ in NAV] + ["/guide", "/systeme/etat", "/sante"])
def test_routes_repondent(client, path):
    r = client.get(path)
    assert r.status_code == 200


def test_page_systeme_affiche_les_sondes(client):
    html = client.get("/systeme").text
    assert 'lang="fr"' in html
    assert "Hors ligne" in html and "GPU test" in html
    assert "non mesuré" in html  # utilisation GPU absente : jamais de chiffre inventé
    assert 'aria-current="page"' in html


def test_guide_montre_les_composants(client):
    html = client.get("/guide").text
    for cls in ("btn-primary", "badge-ok", "badge-fail", "badge-run", "badge-wait", "timeline"):
        assert cls in html
    assert "Non conforme" not in html


def test_demarrage_modele_inconnu_refuse(client):
    r = client.post("/systeme/llama/demarrer", data={"model": "70b"})
    assert r.status_code == 200
    assert "modèle inconnu" in r.text
    assert r.headers.get("HX-Trigger") == "refresh-system"


# ---------- écoute locale uniquement ----------


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "", "192.168.1.10", "localhost", "127.0.0.2"])
def test_refuse_toute_adresse_hors_127(host):
    with pytest.raises(HostRefused):
        check_host(host)


def test_accepte_127():
    assert check_host("127.0.0.1") == "127.0.0.1"


def test_cli_refuse_0000(capsys):
    assert cli_main(["ui", "--host", "0.0.0.0"]) == 2
    assert "refusée" in capsys.readouterr().out


def test_hote_http_non_local_refuse(client):
    r = client.get("/systeme", headers={"host": "evil.example:8765"})
    assert r.status_code == 403


def test_post_autre_origine_refuse(client):
    r = client.post("/systeme/llama/arreter", headers={"origin": "http://evil.example"})
    assert r.status_code == 403


def test_entetes_de_securite(client):
    r = client.get("/guide")
    assert "default-src 'self'" in r.headers["content-security-policy"]


# ---------- 100 % hors ligne ----------

_EXTERNAL = re.compile(
    r"""(?:src|href|action)\s*=\s*["'](?:https?:)?//|url\(\s*["']?(?:https?:)?//""", re.I
)


def test_aucune_ressource_distante_dans_les_gabarits_et_le_css():
    files = [
        *UI_DIR.joinpath("templates").rglob("*.html"),
        *UI_DIR.joinpath("static").rglob("*.css"),
    ]
    offenders = [str(f) for f in files if _EXTERNAL.search(f.read_text(encoding="utf-8"))]
    assert offenders == []


def test_pages_rendues_sans_ressource_distante(client):
    for path in [p for p, *_ in NAV] + ["/guide"]:
        assert not _EXTERNAL.search(client.get(path).text), path


def test_ressources_locales_presentes(client):
    for res in (
        "/static/vendor/htmx.min.js",
        "/static/fonts/inter-latin-wght-normal.woff2",
        "/static/fonts/jetbrains-mono-latin-wght-normal.woff2",
        "/static/css/app.css",
        "/static/js/app.js",
    ):
        assert client.get(res).status_code == 200, res


# ---------- charte ----------


def test_contrastes_wcag_aa():
    rows = contrast.report()
    assert {r["theme"] for r in rows} == {"sombre", "clair"}
    echecs = [r for r in rows if not r["ok"]]
    assert echecs == []


def test_charte_couleurs_imposees():
    t = contrast.themes()
    assert t["sombre"]["--bg"] == "#14171c" and t["sombre"]["--surface"] == "#1b1f26"
    assert t["sombre"]["--text"] == "#e3e6eb" and t["sombre"]["--text-2"] == "#9aa3af"
    assert t["clair"]["--bg"] == "#f6f7f9" and t["clair"]["--surface"] == "#ffffff"
    assert t["clair"]["--text"] == "#1f2328"
    for theme in t.values():
        assert theme["--accent"] == "#4c8dff"
        assert theme["--bg"].lower() not in ("#000", "#000000", "#fff", "#ffffff")


# ---------- sondes ----------


def test_vitesse_lue_dans_le_journal(tmp_path: Path):
    rec = {"ts": "2026-11-22T10:00:00", "timings": {"predicted_per_second": 51.23}}
    (tmp_path / "a.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    sp = system.last_llm_speed(tmp_path)
    assert sp is not None and sp["tg"] == 51.2 and sp["pp"] is None


def test_vitesse_absente_vaut_none(tmp_path: Path):
    assert system.last_llm_speed(tmp_path) is None
    assert system.last_llm_speed(tmp_path / "absent") is None


# ---------- /metrics ----------

METRICS = """# HELP llamacpp:prompt_tokens_seconds Average prompt throughput in tokens/s.
# TYPE llamacpp:prompt_tokens_seconds gauge
llamacpp:prompt_tokens_seconds 1234.56
llamacpp:predicted_tokens_seconds 47.31
llamacpp:tokens_predicted_total 128
llamacpp:prompt_tokens_total 40
llamacpp:requests_processing 0
"""


def test_parse_metrics():
    m = system.parse_metrics(METRICS)
    assert m["predicted_tokens_seconds"] == 47.31
    assert m["tokens_predicted_total"] == 128
    assert "HELP" not in " ".join(m)


def test_vitesse_calculee_sur_les_compteurs_cumules():
    # Jauges remises à 0 par une lecture précédente : la vitesse vient des compteurs cumulés.
    m = system.parse_metrics(METRICS)
    m.update(predicted_tokens_seconds=0, prompt_tokens_seconds=0)
    m.update(tokens_predicted_seconds_total=2.97108, prompt_seconds_total=0.341556)
    m["prompt_tokens_total"] = 28
    sp = system.speed_from_metrics(m)
    assert sp["tg"] == 43.1 and sp["pp"] == 82.0 and sp["tokens_predicted"] == 128


def test_metrics_sans_generation():
    sp = system.speed_from_metrics({"tokens_predicted_total": 0})
    assert sp["tg"] is None and sp["tokens_predicted"] == 0
    assert system.speed_from_metrics({}) is None


# ---------- arrêt ciblé de llama-server ----------

NETSTAT = """
Connexions actives

  Proto  Adresse locale         Adresse distante       État
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1200
  TCP    127.0.0.1:8080         0.0.0.0:0              LISTENING       4242
  TCP    127.0.0.1:8080         127.0.0.1:50123        ESTABLISHED     4242
  TCP    127.0.0.1:18080        0.0.0.0:0              LISTENING       5555
  TCP    127.0.0.1:50123        127.0.0.1:8080         ESTABLISHED     7777
"""


def test_parse_netstat_ne_garde_que_le_port_en_ecoute():
    assert system.parse_netstat_listeners(NETSTAT, 8080) == [4242]
    assert system.parse_netstat_listeners(NETSTAT, 9999) == []


class FakeRun:
    """Remplace system._run : répond à netstat / tasklist / powershell, enregistre taskkill."""

    def __init__(self, image="llama-server.exe", parent=999, kill_rc=0):
        self.image, self.parent, self.kill_rc = image, parent, kill_rc
        self.calls: list[list[str]] = []

    def __call__(self, cmd, timeout=6.0):
        import subprocess

        self.calls.append(cmd)
        out, rc = "", 0
        if cmd[0] == "netstat":
            out = NETSTAT
        elif cmd[0] == "tasklist":
            out = f'"{self.image}","4242","Console","1","1 000 Ko"\n'
        elif cmd[0] == "powershell":
            out = f"{self.parent}\n"
        elif cmd[0] == "taskkill":
            rc = self.kill_rc
        return subprocess.CompletedProcess(cmd, rc, out, "")

    @property
    def kills(self):
        return [c for c in self.calls if c[0] == "taskkill"]


@pytest.fixture
def fake_run(monkeypatch, tmp_path):
    fake = FakeRun()
    monkeypatch.setattr(system, "_run", fake)
    monkeypatch.setattr(system, "LLAMA_UI_STATE", tmp_path / "llama-ui.json")
    monkeypatch.setattr(system.sys, "platform", "win32")
    return fake


def test_arret_vise_uniquement_le_pid_du_port(fake_run):
    res = system.stop_llama(4242, 8080)
    assert res.ok
    assert fake_run.kills == [["taskkill", "/PID", "4242", "/F"]]
    assert not any("/IM" in c for c in fake_run.calls)


def test_arret_refuse_si_le_pid_a_change(fake_run):
    res = system.stop_llama(1111, 8080)
    assert not res.ok and "a changé" in res.message
    assert fake_run.kills == []


def test_arret_refuse_si_ce_n_est_pas_llama_server(fake_run):
    fake_run.image = "python.exe"
    res = system.stop_llama(4242, 8080)
    assert not res.ok and "n'est pas llama-server.exe" in res.message
    assert fake_run.kills == []


def test_arret_rien_sur_le_port(fake_run):
    res = system.stop_llama(4242, 9999)
    assert not res.ok and "aucun processus" in res.message
    assert fake_run.kills == []


def test_origine_lance_par_interface(fake_run):
    system._write_state({"launcher_pid": 999, "model": "9b", "started_at": "2026-11-22T13:00:00"})
    proc = system.find_llama(8080)
    assert proc is not None and proc.pid == 4242 and proc.by_ui and proc.model == "9b"
    fake_run.parent = 123  # autre parent : pas lancé par l'interface
    assert system.find_llama(8080).by_ui is False


def test_confirmation_signale_un_serveur_externe(client, fake_run):
    html = client.get("/systeme/llama/confirmer-arret").text
    assert "PID 4242" in html
    assert "pas été lancé par l'interface" in html
    assert 'name="pid" value="4242"' in html


def test_confirmation_serveur_de_l_interface(client, fake_run):
    system._write_state({"launcher_pid": 999, "model": "9b", "started_at": "2026-11-22T13:00:00"})
    html = client.get("/systeme/llama/confirmer-arret").text
    assert "Lancé par cette interface" in html and "pas été lancé" not in html


def test_route_arret_transmet_le_pid(client, fake_run):
    r = client.post("/systeme/llama/arreter", data={"pid": "4242"})
    assert "arrêté" in r.text
    assert fake_run.kills == [["taskkill", "/PID", "4242", "/F"]]


def test_route_arret_sans_pid_ne_tue_rien(client, fake_run):
    r = client.post("/systeme/llama/arreter", data={})
    assert "PID manquant" in r.text
    assert fake_run.kills == []
