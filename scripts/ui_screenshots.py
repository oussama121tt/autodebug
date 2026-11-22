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

import uvicorn
from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

from autodebug.config import REPO_ROOT
from autodebug.ui.app import create_app

OUT = REPO_ROOT / "docs" / "ui"
SCREENS = [
    ("systeme", "/systeme"),
    ("guide", "/guide"),
    ("en-attente", "/historique"),
]
THEMES = ("dark", "light")
VIEWPORT = {"width": 1366, "height": 768}


def _serve(port: int) -> uvicorn.Server:
    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning")
    )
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
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    server = _serve(args.port)
    base = f"http://127.0.0.1:{args.port}"
    try:
        with sync_playwright() as p:
            browser = _browser(p)
            for theme in THEMES:
                ctx = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
                ctx.add_init_script(f"localStorage.setItem('autodebug.theme', '{theme}')")
                page = ctx.new_page()
                for name, path in SCREENS:
                    page.goto(base + path, wait_until="networkidle")
                    page.evaluate("document.fonts.ready")
                    target = OUT / f"{name}-{'sombre' if theme == 'dark' else 'clair'}.png"
                    page.screenshot(path=str(target), full_page=True)
                    print(f"capture : {target.relative_to(REPO_ROOT)}")
                ctx.close()
            browser.close()
    finally:
        server.should_exit = True
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
