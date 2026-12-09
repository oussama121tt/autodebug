"""Interface enrichie sans modifier les fichiers gelés de ``autodebug.ui``.

On reprend l'application historique (middleware, routes de suivi, rapport, système), puis on
remplace seulement ``GET /`` et ``POST /analyse`` par des versions servies depuis le dossier
de templates/static de la couche d'entrée. Le manager est une sous-classe de ``RunManager``.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import ChoiceLoader, Environment, FileSystemLoader
from starlette.concurrency import run_in_threadpool

from autodebug import __version__
from autodebug.localize import RRF_K
from autodebug.ui import app as app_gel
from autodebug.ui import runs as runs_gel
from autodebug.ui import system
from autodebug.ui.fmt import fr_datetime, fr_number, path_parts, path_short
from autodebug_entree.ui_runs import EntryRunManager

# Référence à la fabrique gelée, prise à l'import : ``cli.cmd_ui`` remplace ensuite
# ``app_gel.create_app`` par ``create_app`` ci-dessous ; l'appeler par l'attribut du module
# reviendrait à s'appeler soi-même (RecursionError constatée le 09/12/2026).
_CREATE_APP_GEL = app_gel.create_app

ENTREE_DIR = Path(__file__).resolve().parent / "ui"
TEMPLATES_DIR = ENTREE_DIR / "templates"
STATIC_DIR = ENTREE_DIR / "static"


def _remplacer_route(app: FastAPI, chemin: str, methode: str) -> None:
    app.router.routes[:] = [
        route
        for route in app.router.routes
        if not (
            getattr(route, "path", None) == chemin and methode in getattr(route, "methods", set())
        )
    ]


def create_app(
    dev: bool = False,
    manager: EntryRunManager | None = None,
    inputs_dir: Path | None = None,
) -> FastAPI:
    """``inputs_dir`` injecte la racine des copies de travail (défaut ``data/inputs``)."""
    mgr = manager or EntryRunManager()
    app = _CREATE_APP_GEL(dev=dev, manager=mgr)

    env = Environment(
        loader=ChoiceLoader(
            [FileSystemLoader(TEMPLATES_DIR), FileSystemLoader(app_gel.UI_DIR / "templates")]
        ),
        autoescape=True,
    )
    templates = Jinja2Templates(env=env)
    templates.env.globals.update(
        nav=app_gel.NAV,
        version=__version__,
        steps=app_gel.STEPS,
        dev=dev,
        meter_warn_at=app_gel.METER_WARN_AT,
        rrf_k=RRF_K,
        status_labels=runs_gel.STATUS_LABELS,
    )
    templates.env.filters.update(
        fr=fr_number, date=fr_datetime, path_parts=path_parts, path_short=path_short
    )
    app.mount("/entree-static", StaticFiles(directory=STATIC_DIR), name="entree-static")

    def page(request: Request, name: str, **ctx) -> HTMLResponse:
        ctx.setdefault("current", request.url.path)
        return templates.TemplateResponse(request, name, ctx)

    def nouvelle(request: Request) -> HTMLResponse:
        llm = system.probe_llama()
        return page(
            request,
            "nouvelle.html",
            cases=runs_gel.toy_cases(),
            llm=llm,
            podman=system.probe_podman(),
            active=mgr.active(),
            model=app_gel.model_name(llm.data.get("model")),
        )

    async def lancer(request: Request) -> Response:
        form = await app_gel._form(request)
        llm = await run_in_threadpool(system.probe_llama)
        if not llm.ok:
            msg = "llama-server ne répond pas : démarrez-le depuis l'écran Système."
            return page(request, "partials/action_result.html", result=system.Probe(False, msg))
        model = app_gel.model_name(llm.data.get("model")) or "inconnu"
        source = form.get("source", "toy")
        if source == "toy":  # comportement historique, inchangé
            run, err = mgr.start_toy(form.get("case", ""), form.get("issue", ""), model)
        elif source in {"local", "github"}:
            from autodebug_entree.source_github import GitHubInputError, clone, resolve_repo

            try:
                if source == "local":
                    repo = resolve_repo(path=form.get("path", ""), dest_root=inputs_dir)
                    url = ref = None
                else:
                    cloned = await run_in_threadpool(
                        clone,
                        form.get("url", ""),
                        ref=form.get("ref") or None,
                        dest_root=inputs_dir,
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

    _remplacer_route(app, "/", "GET")
    _remplacer_route(app, "/analyse", "POST")
    app.add_api_route("/", nouvelle, methods=["GET"], response_class=HTMLResponse)
    app.add_api_route("/analyse", lancer, methods=["POST"], response_class=HTMLResponse)
    return app
