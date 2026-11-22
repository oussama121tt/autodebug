"""Application FastAPI de l'interface graphique (100 % locale).

Routes : Système, pages d'attente des écrans pas encore prêts, guide de style (mode --dev).
Sécurité : l'application n'écoute que sur 127.0.0.1 (voir ``server.py``) ; ce module refuse en plus
toute requête dont l'en-tête Host n'est pas local (protection contre le DNS rebinding) et toute
requête modifiante venant d'une autre origine (protection CSRF).
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from autodebug import __version__
from autodebug.ui import contrast, system
from autodebug.ui.fmt import fr_datetime, fr_number, path_parts, path_short

UI_DIR = Path(__file__).resolve().parent
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
METER_WARN_AT = 85  # jauges : orange + icône d'alerte à partir de ce pourcentage

# Navigation : (chemin, libellé, icône, écran prêt). Un écran pas prêt est grisé, badge « bientôt ».
NAV = [
    ("/", "Nouvelle analyse", "plus", False),
    ("/analyse", "Analyse en direct", "activity", False),
    ("/historique", "Historique", "history", False),
    ("/resultats", "Évaluation", "chart", False),
    ("/systeme", "Système", "cpu", True),
]
PENDING = {path: (label, icon) for path, label, icon, ready in NAV if not ready}

STEPS = [
    ("lire", "Lire"),
    ("indexer", "Indexer"),
    ("reproduire", "Reproduire"),
    ("localiser", "Localiser"),
    ("expliquer", "Expliquer"),
    ("generer", "Générer"),
    ("valider", "Valider"),
    ("choisir", "Choisir"),
]


def _hostname(value: str) -> str:
    return (urlsplit(f"//{value}").hostname or "").lower()


async def _form(request: Request) -> dict[str, str]:
    """Formulaire urlencodé simple (évite la dépendance python-multipart)."""
    body = (await request.body())[:10_000].decode("utf-8", errors="replace")
    return {k: v[0] for k, v in parse_qs(body).items()}


def create_app(dev: bool = False) -> FastAPI:
    """``dev`` : mode développement (guide de style visible et accessible)."""
    app = FastAPI(title="autodebug", version=__version__, docs_url=None, redoc_url=None)
    templates = Jinja2Templates(directory=UI_DIR / "templates")
    templates.env.globals.update(
        nav=NAV, version=__version__, steps=STEPS, dev=dev, meter_warn_at=METER_WARN_AT
    )
    templates.env.filters.update(
        fr=fr_number, date=fr_datetime, path_parts=path_parts, path_short=path_short
    )
    app.mount("/static", StaticFiles(directory=UI_DIR / "static"), name="static")

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if _hostname(request.headers.get("host", "")) not in LOCAL_HOSTS:
            return PlainTextResponse("Hôte refusé : interface locale uniquement.", status_code=403)
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin and _hostname(urlsplit(origin).netloc) not in LOCAL_HOSTS:
                return PlainTextResponse("Origine refusée.", status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'",
        )
        return response

    def page(request: Request, name: str, **ctx) -> HTMLResponse:
        ctx.setdefault("current", request.url.path)
        return templates.TemplateResponse(request, name, ctx)

    def system_ctx() -> dict:
        return {
            "probes": system.collect(),
            "at": system.collected_at(),
            "models": system.LLAMA_MODELS,
            "port": system.LLAMA_PORT,
        }

    @app.get("/systeme", response_class=HTMLResponse)
    def systeme(request: Request) -> HTMLResponse:
        return page(request, "systeme.html", oob=False, **system_ctx())

    @app.get("/systeme/etat", response_class=HTMLResponse)
    def systeme_etat(request: Request) -> HTMLResponse:
        # oob : l'heure de lecture et les boutons Démarrer / Arrêter, hors de la zone des cartes,
        # sont mis à jour dans la même réponse (hx-swap-oob).
        return page(request, "partials/system_cards.html", oob=True, **system_ctx())

    @app.post("/systeme/llama/demarrer", response_class=HTMLResponse)
    async def llama_start(request: Request) -> HTMLResponse:
        model = (await _form(request)).get("model", "9b")
        result = await run_in_threadpool(system.start_llama, model)
        resp = page(request, "partials/action_result.html", result=result)
        resp.headers["HX-Trigger"] = "refresh-system"
        return resp

    @app.get("/systeme/llama/confirmer-arret", response_class=HTMLResponse)
    def llama_confirm_stop(request: Request) -> HTMLResponse:
        return page(
            request,
            "partials/confirm_stop.html",
            proc=system.find_llama(system.LLAMA_PORT),
            port=system.LLAMA_PORT,
            image=system.LLAMA_IMAGE,
        )

    @app.get("/systeme/llama/annuler", response_class=HTMLResponse)
    def llama_cancel() -> HTMLResponse:
        return HTMLResponse("")

    @app.post("/systeme/llama/arreter", response_class=HTMLResponse)
    async def llama_stop(request: Request) -> HTMLResponse:
        raw = (await _form(request)).get("pid", "")
        if not raw.isdigit():
            result = system.Probe(False, "PID manquant : rien n'est arrêté")
        else:
            result = await run_in_threadpool(system.stop_llama, int(raw), system.LLAMA_PORT)
        resp = page(request, "partials/action_result.html", result=result)
        resp.headers["HX-Trigger"] = "refresh-system"
        return resp

    if dev:

        @app.get("/guide", response_class=HTMLResponse)
        def guide(request: Request) -> HTMLResponse:
            return page(request, "guide.html", contrast=contrast.report())

    @app.get("/sante")
    def sante() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    def pending_view(path: str):
        label, icon = PENDING[path]

        def view(request: Request) -> HTMLResponse:
            return page(request, "pending.html", title=label, icon_name=icon)

        return view

    for path in PENDING:
        app.add_api_route(path, pending_view(path), methods=["GET"], response_class=HTMLResponse)

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    return app
