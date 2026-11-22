"""Captures d'écran automatiques de l'interface (Playwright, Apache 2.0), dans les deux thèmes.

Usage : python -m uv run --extra uishots python -m scripts.ui_screenshots [--port 8766]

Lance l'interface sur 127.0.0.1 dans un fil, puis capture chaque écran en 1366x768 (pleine page)
dans docs/ui/<écran>-<thème>.png. Navigateur : Edge ou Chrome déjà installé (canal « msedge » puis
« chrome »), sinon le Chromium de Playwright s'il a été téléchargé.
"""

from __future__ import annotations

import argparse
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

from autodebug.config import REPO_ROOT
from autodebug.ui import runs
from autodebug.ui.app import create_app

OUT = REPO_ROOT / "docs" / "ui"
# (nom, chemin, action, mode dev, capturé par défaut). L'action prépare l'état à capturer et ne
# modifie rien. « systeme » et « systeme-arret » supposent llama-server lancé ; « systeme-arrete »
# le suppose arrêté : on le demande explicitement (--ecrans systeme-arrete). Les écrans d'une
# analyse ({run}) demandent --analyse <id> ; « analyse-direct » se capture pendant l'analyse.
SCREENS = [
    ("systeme", "/systeme", None, False, True),
    ("systeme-arret", "/systeme", "confirmer-arret", False, True),
    ("systeme-arrete", "/systeme", None, False, False),
    ("guide", "/guide", None, True, True),
    ("en-attente", "/historique", None, False, True),
    ("nouvelle", "/", None, False, True),
    ("analyse-direct", "/analyse/{run}", None, False, False),
    ("analyse", "/analyse/{run}", None, False, False),
    ("rapport", "/analyse/{run}/rapport", None, False, False),
]
THEMES = ("dark", "light")
VIEWPORT = {"width": 1366, "height": 768}


def _serve(port: int, dev: bool, runs_dir: Path | None) -> uvicorn.Server:
    manager = runs.RunManager(root=runs_dir) if runs_dir else None
    app = create_app(dev=dev, manager=manager)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/sante", timeout=1)
            return server
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("l'interface ne démarre pas")


def _browser(p):
    for channel in ("msedge", "chrome", None):
        try:
            return p.chromium.launch(channel=channel) if channel else p.chromium.launch()
        except PWError:
            continue
    raise RuntimeError("aucun navigateur Chromium disponible (Edge, Chrome ou playwright install)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument(
        "--ecrans", nargs="*", help="noms d'écrans à capturer (défaut : tous), ex. systeme"
    )
    ap.add_argument("--analyse", help="identifiant d'analyse pour les écrans analyse / rapport")
    ap.add_argument("--runs-dir", type=Path, help="dossier des analyses (défaut : data/ui_runs)")
    ap.add_argument("--sortie", type=Path, default=OUT, help="dossier des captures (docs/ui)")
    args = ap.parse_args()
    screens = [s for s in SCREENS if (s[0] in args.ecrans if args.ecrans else s[4])]
    if any("{run}" in s[1] for s in screens) and not args.analyse:
        ap.error("--analyse est requis pour les écrans d'une analyse")
    out = args.sortie
    out.mkdir(parents=True, exist_ok=True)
    # Deux instances : normale (écrans) et --dev (guide de style seulement).
    servers = {
        False: _serve(args.port, dev=False, runs_dir=args.runs_dir),
        True: _serve(args.port + 1, dev=True, runs_dir=args.runs_dir),
    }
    bases = {False: f"http://127.0.0.1:{args.port}", True: f"http://127.0.0.1:{args.port + 1}"}
    try:
        with sync_playwright() as p:
            browser = _browser(p)
            for theme in THEMES:
                ctx = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
                ctx.add_init_script(f"localStorage.setItem('autodebug.theme', '{theme}')")
                page = ctx.new_page()
                for name, path, action, dev, _default in screens:
                    url = bases[dev] + path.replace("{run}", args.analyse or "")
                    # Une analyse en direct garde un flux SSE ouvert : jamais « networkidle ».
                    live = name == "analyse-direct"
                    page.goto(url, wait_until="load" if live else "networkidle")
                    if live:
                        page.wait_for_timeout(1500)
                    if action == "confirmer-arret":  # ouvre le panneau, n'arrête rien
                        page.get_by_role("button", name="Arrêter", exact=True).click()
                        page.wait_for_selector("#llama-action .alert")
                    page.evaluate("document.fonts.ready")
                    page.evaluate("window.scrollTo(0, 0)")  # barre latérale collante : haut de page
                    target = out / f"{name}-{'sombre' if theme == 'dark' else 'clair'}.png"
                    page.screenshot(path=str(target), full_page=True)
                    print(f"capture : {target}")
                ctx.close()
            browser.close()
    finally:
        for server in servers.values():
            server.should_exit = True
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
