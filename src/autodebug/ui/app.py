"""Application FastAPI de l'interface graphique (100 % locale).

Routes : Nouvelle analyse, Analyse en direct (SSE), Rapport, Système, pages d'attente des écrans
pas encore prêts, guide de style (mode --dev).
Sécurité : l'application n'écoute que sur 127.0.0.1 (voir ``server.py``) ; ce module refuse en plus
toute requête dont l'en-tête Host n'est pas local (protection contre le DNS rebinding) et toute
requête modifiante venant d'une autre origine (protection CSRF).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import (
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from autodebug import __version__
from autodebug.events import read_events
from autodebug.localize import RRF_K
from autodebug.ui import contrast, runs, system
from autodebug.ui.fmt import fr_datetime, fr_number, path_parts, path_short

UI_DIR = Path(__file__).resolve().parent
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
METER_WARN_AT = 85  # jauges : orange + icône d'alerte à partir de ce pourcentage

# Navigation : (chemin, libellé, icône, écran prêt). Un écran pas prêt est grisé, badge « bientôt ».
NAV = [
    ("/", "Nouvelle analyse", "plus", True),
    ("/analyse", "Analyse en direct", "activity", True),
    ("/historique", "Historique", "history", False),
    ("/resultats", "Évaluation", "chart", False),
    ("/systeme", "Système", "cpu", True),
]
PENDING = {path: (label, icon) for path, label, icon, ready in NAV if not ready}

STEPS = [(ui, label) for _, ui, label in runs.UI_STEPS]
SSE_POLL_S = 0.3


def _hostname(value: str) -> str:
    return (urlsplit(f"//{value}").hostname or "").lower()


async def _form(request: Request) -> dict[str, str]:
    """Formulaire urlencodé simple (évite la dépendance python-multipart)."""
    body = (await request.body())[:200_000].decode("utf-8", errors="replace")
    return {k: v[0] for k, v in parse_qs(body).items()}


def model_name(model_file: str | None) -> str | None:
    """Nom envoyé à llama-server d'après le fichier : Qwen3.5-9B-Q4_K_M.gguf -> qwen3.5-9b."""
    if not model_file:
        return None
    stem = Path(model_file).stem
    parts = stem.split("-")
    return "-".join(parts[:2]).lower() if len(parts) >= 2 else stem.lower()


def _sse(event: dict) -> str:
    """Message SSE léger : l'affichage est recalculé côté serveur (fragment), pas dans le client."""
    keys = ("seq", "ts", "kind", "step", "ok", "text", "status")
    light = {k: event.get(k) for k in keys if k in event}
    if "step" in light:
        light["ui_step"] = runs.PIPE_TO_UI.get(light["step"])
    return f"id: {event.get('seq')}\ndata: {json.dumps(light, ensure_ascii=False)}\n\n"


def create_app(dev: bool = False, manager: runs.RunManager | None = None) -> FastAPI:
    """``dev`` : mode développement (guide de style). ``manager`` : analyses (injectable)."""
    app = FastAPI(title="autodebug", version=__version__, docs_url=None, redoc_url=None)
    mgr = manager or runs.RunManager()
    templates = Jinja2Templates(directory=UI_DIR / "templates")
    templates.env.globals.update(
        nav=NAV,
        version=__version__,
        steps=STEPS,
        dev=dev,
        meter_warn_at=METER_WARN_AT,
        rrf_k=RRF_K,
        status_labels=runs.STATUS_LABELS,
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

    # ---------- Nouvelle analyse ----------

    @app.get("/", response_class=HTMLResponse)
    def nouvelle(request: Request) -> HTMLResponse:
        llm = system.probe_llama()
        return page(
            request,
            "nouvelle.html",
            cases=runs.toy_cases(),
            llm=llm,
            podman=system.probe_podman(),
            active=mgr.active(),
            model=model_name(llm.data.get("model")),
        )

    @app.post("/analyse", response_class=HTMLResponse)
    async def lancer(request: Request) -> Response:
        form = await _form(request)
        llm = await run_in_threadpool(system.probe_llama)
        if not llm.ok:
            msg = "llama-server ne répond pas : démarrez-le depuis l'écran Système."
            return page(request, "partials/action_result.html", result=system.Probe(False, msg))
        model = model_name(llm.data.get("model")) or "inconnu"
        source = form.get("source", "toy")
        if source == "toy":  # comportement historique, inchangé
            run, err = mgr.start_toy(form.get("case", ""), form.get("issue", ""), model)
        elif source in {"local", "github"}:
            from autodebug.source_github import GitHubInputError, clone, resolve_repo

            try:
                if source == "local":
                    repo = resolve_repo(path=form.get("path", ""))
                    url = ref = None
                else:
                    cloned = await run_in_threadpool(
                        clone, form.get("url", ""), ref=form.get("ref") or None
                    )
                    repo, url, ref = cloned.path, cloned.url, cloned.ref
            except GitHubInputError as exc:
                return page(
                    request, "partials/action_result.html", result=system.Probe(False, str(exc))
                )
            run, err = mgr.start_repo(
                repo, form.get("issue", ""), model, source=source, url=url, ref=ref
            )
        else:
            run, err = None, f"source inconnue : {source}"
        if run is None:
            return page(request, "partials/action_result.html", result=system.Probe(False, err))
        resp = HTMLResponse("")
        resp.headers["HX-Redirect"] = f"/analyse/{run.id}"
        return resp

    # ---------- Analyse en direct ----------

    def _run_or_404(run_id: str) -> Path | None:
        return runs.run_dir(run_id, mgr.root)

    @app.get("/analyse", response_class=HTMLResponse)
    def analyse_courante(request: Request) -> Response:
        active = mgr.active()
        if active is not None:
            return RedirectResponse(f"/analyse/{active.id}", status_code=303)
        recent = runs.list_runs(mgr.root)
        return page(request, "analyse_vide.html", recent=recent[:5])

    @app.get("/analyse/{run_id}", response_class=HTMLResponse)
    def analyse(request: Request, run_id: str) -> Response:
        path = _run_or_404(run_id)
        if path is None:
            return page(request, "analyse_vide.html", recent=[], missing=run_id)
        st = runs.load_state(path)
        return page(request, "analyse.html", st=st, run_id=run_id, current="/analyse")

    @app.get("/analyse/{run_id}/vue", response_class=HTMLResponse)
    def analyse_vue(request: Request, run_id: str) -> Response:
        path = _run_or_404(run_id)
        if path is None:
            return HTMLResponse("", status_code=404)
        st = runs.load_state(path)
        return page(request, "partials/run_view.html", st=st, run_id=run_id)

    @app.get("/analyse/{run_id}/flux")
    async def analyse_flux(request: Request, run_id: str, depuis: int = 0) -> Response:
        path = _run_or_404(run_id)
        if path is None:
            return PlainTextResponse("analyse inconnue", status_code=404)
        header = request.headers.get("last-event-id", "")
        last = int(header) if header.isdigit() else max(depuis, 0)
        events_path = path / "events.jsonl"

        async def stream():
            nonlocal last
            idle = 0
            while not await request.is_disconnected():
                new = read_events(events_path, start=last)
                for ev in new:
                    last = int(ev.get("seq", last))
                    yield _sse(ev)
                if any(ev.get("kind") == "run_end" for ev in new):
                    yield "event: fin\ndata: {}\n\n"
                    return
                if not new:
                    st_end = last and read_events(events_path, start=last - 1)
                    if st_end and st_end[-1].get("kind") == "run_end":
                        yield "event: fin\ndata: {}\n\n"
                        return
                    idle += 1
                    if idle % 50 == 0:
                        yield ": maintien\n\n"
                await asyncio.sleep(SSE_POLL_S)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/analyse/{run_id}/arreter", response_class=HTMLResponse)
    def analyse_arreter(request: Request, run_id: str) -> HTMLResponse:
        ok = mgr.stop(run_id)
        msg = (
            "Arrêt demandé : l'analyse s'arrête à la fin de l'opération en cours "
            "(appel LLM ou exécution de tests)."
            if ok
            else "Cette analyse n'est pas en cours."
        )
        return page(request, "partials/action_result.html", result=system.Probe(ok, msg))

    # ---------- Rapport ----------

    @app.get("/analyse/{run_id}/rapport", response_class=HTMLResponse)
    def rapport(request: Request, run_id: str) -> Response:
        path = _run_or_404(run_id)
        if path is None:
            return page(request, "analyse_vide.html", recent=[], missing=run_id)
        st = runs.load_state(path)
        return page(request, "rapport.html", st=st, run_id=run_id, current="/analyse")

    @app.get("/analyse/{run_id}/rapport.md")
    def rapport_md(run_id: str) -> Response:
        path = _run_or_404(run_id)
        if path is None:
            return PlainTextResponse("analyse inconnue", status_code=404)
        body = runs.report_markdown(runs.load_state(path), run_id)
        return Response(
            body.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="rapport-{run_id}.md"'},
        )

    @app.get("/analyse/{run_id}/rapport.json")
    def rapport_json(run_id: str) -> Response:
        path = _run_or_404(run_id)
        if path is None:
            return PlainTextResponse("analyse inconnue", status_code=404)
        data = runs.report_json(runs.load_state(path), run_id)
        return Response(
            json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="rapport-{run_id}.json"'},
        )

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
