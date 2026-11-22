"""Application FastAPI de l'interface graphique (100 % locale).

Routes U1 : Système, guide de style, et pages en attente pour les écrans des phases suivantes.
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

UI_DIR = Path(__file__).resolve().parent
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Navigation : (chemin, libellé, icône, phase où l'écran arrive)
NAV = [
    ("/", "Nouvelle analyse", "plus", "U2"),
    ("/analyse", "Analyse en direct", "activity", "U2"),
    ("/historique", "Historique", "history", "U3"),
    ("/resultats", "Évaluation", "chart", "U4"),
    ("/systeme", "Système", "cpu", None),
]
PENDING = {path: (label, icon, phase) for path, label, icon, phase in NAV if phase}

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


def fr_number(value, digits: int | None = None) -> str:
    """Nombre au format français : virgule décimale, espace fine insécable pour les milliers."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return "" if value is None else str(value)
    text = f"{value:,.{digits}f}" if digits is not None else f"{value:,}"
    return text.replace(",", "\u202f").replace(".", ",")


def _hostname(value: str) -> str:
    return (urlsplit(f"//{value}").hostname or "").lower()


async def _form(request: Request) -> dict[str, str]:
    """Formulaire urlencodé simple (évite la dépendance python-multipart)."""
    body = (await request.body())[:10_000].decode("utf-8", errors="replace")
    return {k: v[0] for k, v in parse_qs(body).items()}


def create_app() -> FastAPI:
    app = FastAPI(title="autodebug", version=__version__, docs_url=None, redoc_url=None)
    templates = Jinja2Templates(directory=UI_DIR / "templates")
    templates.env.globals.update(nav=NAV, version=__version__, steps=STEPS)
    templates.env.filters["fr"] = fr_number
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

    @app.get("/systeme", response_class=HTMLResponse)
    def systeme(request: Request) -> HTMLResponse:
        return page(
            request,
            "systeme.html",
            probes=system.collect(),
            at=system.collected_at(),
            models=system.LLAMA_MODELS,
        )

    @app.get("/systeme/etat", response_class=HTMLResponse)
    def systeme_etat(request: Request) -> HTMLResponse:
        return page(
            request,
            "partials/system_cards.html",
            probes=system.collect(),
            at=system.collected_at(),
            models=system.LLAMA_MODELS,
        )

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

    @app.get("/guide", response_class=HTMLResponse)
    def guide(request: Request) -> HTMLResponse:
        return page(request, "guide.html", contrast=contrast.report())

    @app.get("/sante")
    def sante() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    def pending_view(path: str):
        label, icon, phase = PENDING[path]

        def view(request: Request) -> HTMLResponse:
            return page(request, "pending.html", title=label, icon_name=icon, phase=phase)

        return view

    for path in PENDING:
        app.add_api_route(path, pending_view(path), methods=["GET"], response_class=HTMLResponse)

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    return app
