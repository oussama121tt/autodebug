"""Interface « pipeline » : une page sobre qui suit les 5 étapes de l'agent, de haut en bas.

Hors du gel : rien n'est modifié dans ``autodebug.ui`` ni dans le pipeline. Les polices et les
couleurs (thème clair/sombre) sont reprises de la feuille de style de l'interface historique,
servie en lecture seule. Les données affichées viennent uniquement du journal d'événements de
l'analyse (``events.jsonl``), transformé par ``pipeline_vue.vue``.

Pages : ``/`` (lancer : bug jouet ou dossier local ; en direct ou en rejeu) et ``/analyse/<id>``
(le pipeline). API : ``/api/analyse/<id>`` (vue JSON, relue à chaque appel).
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from autodebug import __version__
from autodebug.events import read_events
from autodebug.ui import app as app_gel
from autodebug.ui import runs, system
from autodebug_entree.pipeline_runs import PipelineRunManager, journaux
from autodebug_entree.pipeline_vue import ETAPES, bandeau, nom_modele, vue

ENTREE_DIR = Path(__file__).resolve().parent / "ui"
DEFAUT = "bug_units_kib"  # cas de la démo, présélectionné


def _meta(run_dir: Path) -> dict:
    try:
        return json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def modele_analyse(run_dir: Path, meta: dict | None = None) -> str | None:
    """Modèle qui a écrit les réponses de l'analyse : nom lu sur llama-server au lancement
    (``vue_meta.json``), sinon le modèle d'origine d'un rejeu, sinon le nom du ``meta.json``."""
    meta = meta if meta is not None else _meta(run_dir)
    try:
        nom = json.loads((run_dir / "vue_meta.json").read_text(encoding="utf-8")).get("modele")
    except (OSError, ValueError):
        nom = None
    if nom:
        return nom
    if meta.get("mode") == "rejeu":
        return meta.get("modele_origine")
    return meta.get("model")


def create_app(
    manager: PipelineRunManager | None = None,
    inputs_dir: Path | None = None,
    llm_probe=None,
) -> FastAPI:
    """``llm_probe`` injecte la sonde de llama-server (tests) ; défaut ``system.probe_llama``."""
    mgr = manager or PipelineRunManager()
    probe = llm_probe or system.probe_llama
    app = FastAPI(title="autodebug — pipeline", docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=app_gel.UI_DIR / "static"), name="static")
    app.mount("/entree-static", StaticFiles(directory=ENTREE_DIR / "static"), name="entree-static")
    templates = Jinja2Templates(directory=ENTREE_DIR / "templates")
    templates.env.globals.update(version=__version__)

    def page(request: Request, name: str, **ctx) -> HTMLResponse:
        return templates.TemplateResponse(request, name, ctx)

    @app.get("/", response_class=HTMLResponse)
    def accueil(request: Request) -> HTMLResponse:
        cases = runs.toy_cases()
        llm = probe()
        active = mgr.active()
        return page(
            request,
            "pipeline_accueil.html",
            cases=cases,
            journaux={
                c["name"]: [{"cle": j["cle"], "libelle": j["libelle"]} for j in journaux(c["name"])]
                for c in cases
            },
            llm_ok=llm.ok,
            bandeau=bandeau(None, llm.ok, llm.data.get("model")),
            active=active.id if active else None,
            defaut=DEFAUT
            if any(c["name"] == DEFAUT for c in cases)
            else (cases or [{"name": ""}])[0]["name"],
        )

    @app.post("/api/lancer")
    async def lancer(request: Request) -> JSONResponse:
        try:
            form = await request.json()
        except ValueError:
            return JSONResponse({"erreur": "requête illisible"}, status_code=400)
        source = form.get("source", "toy")
        mode = form.get("mode", "direct")
        if source == "toy" and mode == "rejeu":
            case = str(form.get("case", ""))
            choix = {j["cle"]: j for j in journaux(case)}
            journal = choix.get(str(form.get("journal", "")))
            if journal is None:
                return JSONResponse({"erreur": "choisissez une analyse enregistrée pour ce bug"})
            run, err = mgr.start_replay(
                case, journal["lignes"], journal["origine"], modele=journal.get("modele")
            )
        else:
            llm = await run_in_threadpool(probe)
            if not llm.ok:
                return JSONResponse(
                    {
                        "erreur": "Le modèle local ne répond pas (llama-server, port 8080). "
                        "Démarrez-le, ou choisissez le rejeu."
                    }
                )
            model = app_gel.model_name(llm.data.get("model")) or "inconnu"
            if source == "toy":
                run, err = mgr.start_toy(
                    str(form.get("case", "")), str(form.get("issue", "")), model
                )
            elif source == "local":
                from autodebug_entree.source_github import GitHubInputError, resolve_repo

                try:
                    repo = resolve_repo(path=str(form.get("path", "")), dest_root=inputs_dir)
                except GitHubInputError as exc:
                    return JSONResponse({"erreur": str(exc)})
                run, err = mgr.start_repo(repo, str(form.get("issue", "")), model, source="local")
            else:
                run, err = None, f"source inconnue : {source}"
            if run is not None:  # nom affiché du modèle, lu sur llama-server (/props)
                (run.dir / "vue_meta.json").write_text(
                    json.dumps({"modele": nom_modele(llm.data.get("model"))[0]}),
                    encoding="utf-8",
                    newline="\n",
                )
        if run is None:
            return JSONResponse({"erreur": err})
        return JSONResponse({"id": run.id, "url": f"/analyse/{run.id}"})

    def _dossier(run_id: str) -> Path:
        d = runs.run_dir(run_id, mgr.root)
        if d is None:
            raise HTTPException(404, "analyse inconnue")
        return d

    @app.get("/analyse/{run_id}", response_class=HTMLResponse)
    def analyse(request: Request, run_id: str) -> HTMLResponse:
        d = _dossier(run_id)
        meta = _meta(d)
        if meta.get("mode") == "rejeu":
            band = bandeau(meta, False, None)
        else:
            llm = probe()
            band = bandeau(meta, llm.ok, llm.data.get("model"))
        return page(
            request,
            "pipeline.html",
            run_id=run_id,
            meta=meta,
            bandeau=band,
            nom=meta.get("case") or Path(meta.get("repo") or run_id).name,
            etapes=[{"cle": c, "titre": t} for c, t, _ in ETAPES],
        )

    @app.get("/api/analyse/{run_id}")
    def analyse_json(run_id: str) -> JSONResponse:
        d = _dossier(run_id)
        meta = _meta(d)
        v = vue(
            read_events(d / "events.jsonl"),
            rejeu=meta.get("mode") == "rejeu",
            modele=modele_analyse(d, meta),
        )
        run = mgr.runs.get(run_id)
        v["vivante"] = bool(run and run.alive())
        if not v["fini"] and not v["vivante"] and run is None:
            v["orpheline"] = True  # journal sans fin, analyse lancée par un autre processus
        return JSONResponse(v)

    @app.post("/api/analyse/{run_id}/arreter")
    def arreter(run_id: str) -> JSONResponse:
        _dossier(run_id)
        return JSONResponse({"ok": mgr.stop(run_id)})

    return app


def run(host: str = "127.0.0.1", port: int = 8765) -> None:
    import uvicorn

    uvicorn.run(create_app(), host=host, port=port, log_level="warning")
