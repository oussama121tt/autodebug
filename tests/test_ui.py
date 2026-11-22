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
