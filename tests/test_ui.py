"""Interface graphique (U1, U1b) : routes, écoute locale, hors ligne, contrastes, composants."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from autodebug.cli import main as cli_main
from autodebug.ui import contrast, system
from autodebug.ui.app import NAV, UI_DIR, create_app
from autodebug.ui.fmt import fr_datetime, path_parts, path_short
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


@pytest.fixture
def dev_client(monkeypatch) -> TestClient:
    monkeypatch.setattr(system, "collect", lambda: FAKE)
    return TestClient(create_app(dev=True), base_url="http://127.0.0.1:8765")


# ---------- routes ----------


@pytest.mark.parametrize("path", [p for p, *_ in NAV] + ["/systeme/etat", "/sante"])
def test_routes_repondent(client, path):
    r = client.get(path)
    assert r.status_code == 200


def test_guide_seulement_en_mode_dev(client, dev_client):
    assert client.get("/guide").status_code == 404
    assert 'href="/guide"' not in client.get("/systeme").text
    assert dev_client.get("/guide").status_code == 200
    assert 'href="/guide"' in dev_client.get("/systeme").text


def test_menu_ecrans_pas_prets_grises(client):
    html = client.get("/systeme").text
    assert not re.search(r">U\d<", html)  # plus d'étiquettes de phase
    soon = [label for _, label, _, ready in NAV if not ready]
    assert html.count('class="soon">bientôt<') == len(soon)
    for _, label, _, ready in NAV:
        if not ready:
            assert f"<span>{label}</span>" in html
    assert "Débogage local" in html


def test_page_systeme_affiche_les_sondes(client):
    html = client.get("/systeme").text
    assert 'lang="fr"' in html
    assert "Hors ligne" in html and "GPU test" in html
    assert "non mesuré" in html  # utilisation GPU absente : jamais de chiffre inventé
    assert 'aria-current="page"' in html


def test_guide_montre_les_composants(dev_client):
    html = dev_client.get("/guide").text
    for cls in ("btn-primary", "badge-ok", "badge-fail", "badge-run", "badge-wait", "timeline"):
        assert cls in html
    for cls in ("btn-danger-solid", "meter--warn", "nav-soon", "data-copy", 'class="tip"'):
        assert cls in html
    assert "Non conforme" not in html


# ---------- U1b : formatage et composants ----------


def test_format_de_date_unique():
    assert fr_datetime("2026-11-22T01:03:52") == "22/11/2026 01:03"
    assert fr_datetime("2026-11-22T12:26:03", seconds=True, date=False) == "12:26:03"
    assert fr_datetime("2026-11-22T12:26:03", seconds=True) == "22/11/2026 12:26:03"
    assert fr_datetime(None) == "" and fr_datetime("pas une date") == ""
    # Podman : 7 décimales et fuseau, converti en heure locale
    assert re.fullmatch(
        r"\d\d/\d\d/2026 \d\d:\d\d", fr_datetime("2026-11-22T01:03:52.4335857+01:00")
    )


def test_chemin_coupe_aux_separateurs_et_raccourci_au_milieu():
    long = r"C:\Users\toumi\OneDrive\Bureau\autodebug\data"
    assert path_short(long) == r"C:\Users\…\autodebug\data"
    assert path_short(r"data\logs") == r"data\logs"
    assert path_parts(r"C:\Users\…\autodebug") == ["C:\\", "Users\\", "…\\", "autodebug"]
    assert "".join(path_parts("/a/b/c")) == "/a/b/c"


def test_carte_disque_chemin_complet_au_survol_et_copie(client, monkeypatch):
    long = r"C:\Users\toumi\OneDrive\Bureau\autodebug\data"
    fake = {**FAKE, "disk": system.Probe(True, "ok", {**FAKE["disk"].data, "path": long})}
    monkeypatch.setattr(system, "collect", lambda: fake)
    html = client.get("/systeme").text
    assert f'title="{long}"' in html and f'data-copy="{long}"' in html
    assert "…" in html and "<wbr>" in html


def test_jauge_libelle_explicite_et_alerte(client, monkeypatch):
    html = client.get("/systeme").text
    assert "utilisé 80 %" in html and "meter--warn" not in html  # disque à 80 % : sous le seuil
    fake = {**FAKE, "disk": system.Probe(True, "ok", {**FAKE["disk"].data, "used_pct": 91})}
    monkeypatch.setattr(system, "collect", lambda: fake)
    html = client.get("/systeme").text
    assert "utilisé 91 %" in html and "meter--warn" in html


def test_boutons_selon_l_etat_du_serveur(client, monkeypatch):
    # Serveur arrêté : Démarrer actif, Arrêter désactivé avec sa raison.
    def slots(html: str) -> tuple[str, str]:
        start = html.split('id="btn-start-slot"', 1)[1].split('id="btn-stop-slot"', 1)[0]
        stop = html.split('id="btn-stop-slot"', 1)[1].split('id="llama-action"', 1)[0]
        return start, stop

    start, stop = slots(client.get("/systeme").text)
    assert 'type="submit"' in start and "aria-disabled" not in start
    assert 'aria-disabled="true"' in stop and "rien à arrêter" in stop
    assert "confirmer-arret" not in stop
    # Serveur en ligne : l'inverse.
    on = system.Probe(
        True, "en ligne", {"model": "m.gguf", "n_ctx": 1, "metrics": None, "speed": None}
    )
    monkeypatch.setattr(system, "collect", lambda: {**FAKE, "llm": on})
    start, stop = slots(client.get("/systeme").text)
    assert 'aria-disabled="true"' in start and "Arrêtez-le d&#39;abord" in start
    assert 'type="submit"' not in start
    assert 'hx-get="/systeme/llama/confirmer-arret"' in stop and "aria-disabled" not in stop


def test_actualisation_met_a_jour_heure_et_boutons_hors_bande(client):
    html = client.get("/systeme/etat").text
    for slot in ("last-read", "btn-start-slot", "btn-stop-slot"):
        assert re.search(rf'id="{slot}"[^>]*hx-swap-oob="true"', html), slot
    assert re.search(r"Dernière lecture : <span class=\"num\">\d\d:\d\d:\d\d</span>", html)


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
    # Annuler : bouton secondaire, focus initial, Échap ; Arrêter : bouton plein danger.
    assert re.search(r'class="btn" autofocus data-esc-cancel', html)
    assert 'class="btn btn-danger-solid"' in html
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


# ---------- chargement du modèle : pas de double lancement ----------


class FakeLauncher:
    """Faux Popen : un lanceur qui reste en vie (comme PowerShell pendant le chargement)."""

    launched: ClassVar[list[list[str]]] = []

    def __init__(self, cmd, **_kw):
        FakeLauncher.launched.append(cmd)
        self.pid = 7000 + len(FakeLauncher.launched)

    def wait(self, timeout=None):
        import subprocess

        raise subprocess.TimeoutExpired("x", timeout)


@pytest.fixture
def launch_env(monkeypatch, tmp_path):
    """Windows simulé : aucun serveur, port fermé ; les lanceurs créés sont « vivants »."""
    alive: set[int] = set()
    FakeLauncher.launched = []

    class Launcher(FakeLauncher):
        def __init__(self, cmd, **kw):
            super().__init__(cmd, **kw)
            alive.add(self.pid)

    def fake_run(cmd, timeout=6.0):
        import subprocess

        out = ""
        if cmd[0] == "tasklist":
            pid = int(cmd[2].split()[-1])
            out = f'"powershell.exe","{pid}","Console","1","1 Ko"\n' if pid in alive else ""
        return subprocess.CompletedProcess(cmd, 0, out, "")  # netstat : aucun écouteur

    monkeypatch.setattr(system, "_run", fake_run)
    monkeypatch.setattr(system, "_get_json", lambda *a, **k: None)  # /health : pas de réponse
    monkeypatch.setattr(system, "last_llm_speed", lambda *a, **k: None)
    monkeypatch.setattr(system, "LLAMA_UI_STATE", tmp_path / "llama-ui.json")
    monkeypatch.setattr(system, "LLAMA_UI_LOG", tmp_path / "llama-ui.log")
    monkeypatch.setattr(system.subprocess, "Popen", Launcher)
    monkeypatch.setattr(system.sys, "platform", "win32")
    return alive


def test_deuxieme_demarrage_refuse_pendant_le_chargement(launch_env):
    first = system.start_llama("9b")
    assert first.ok and len(FakeLauncher.launched) == 1
    second = system.start_llama("9b")  # le port n'est pas encore ouvert : c'était le défaut
    assert not second.ok and "déjà en cours" in second.message
    assert len(FakeLauncher.launched) == 1  # aucun second serveur lancé


def test_demarrage_rapide_en_parallele_ne_lance_qu_un_serveur(launch_env):
    import threading

    results = []
    threads = [
        threading.Thread(target=lambda: results.append(system.start_llama("9b"))) for _ in range(6)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(r.ok for r in results) == 1 and len(FakeLauncher.launched) == 1


def test_apres_la_mort_du_lanceur_on_peut_relancer(launch_env):
    assert system.start_llama("9b").ok
    launch_env.clear()  # le lanceur s'est arrêté (serveur arrêté)
    assert system.launcher_alive() is None
    assert system.start_llama("9b").ok and len(FakeLauncher.launched) == 2


def test_probe_signale_le_chargement(launch_env):
    assert system.probe_llama().data["loading"] is False
    system.start_llama("9b")
    probe = system.probe_llama()
    assert not probe.ok and probe.data["loading"] is True


def test_boutons_pendant_le_chargement(client, monkeypatch):
    loading = system.Probe(
        False, "hors ligne", {"speed": None, "listening": False, "loading": True}
    )
    monkeypatch.setattr(system, "collect", lambda: {**FAKE, "llm": loading})
    html = client.get("/systeme").text
    assert "Chargement" in html and "en cours de chargement" in html
    start = html.split('id="btn-start-slot"', 1)[1].split('id="btn-stop-slot"', 1)[0]
    stop = html.split('id="btn-stop-slot"', 1)[1].split('id="llama-action"', 1)[0]
    assert 'aria-disabled="true"' in start and 'type="submit"' not in start
    assert 'aria-disabled="true"' in stop and "se charge" in stop


def test_confirmation_signale_plusieurs_ecouteurs(client, fake_run, monkeypatch):
    two = NETSTAT + "  TCP    127.0.0.1:8080         0.0.0.0:0              LISTENING       5151\n"
    monkeypatch.setattr(system, "_run", lambda cmd, timeout=6.0: _two_listeners(fake_run, two, cmd))
    html = client.get("/systeme/llama/confirmer-arret").text
    assert "2 processus écoutent sur ce port" in html and "5151" in html


def _two_listeners(fake, netstat_text, cmd):
    import subprocess

    if cmd[0] == "netstat":
        return subprocess.CompletedProcess(cmd, 0, netstat_text, "")
    return fake(cmd)
