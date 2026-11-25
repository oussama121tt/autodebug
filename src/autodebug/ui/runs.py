"""Analyses lancées depuis l'interface : exécution en arrière-plan, état, rapport.

Chaque analyse a un dossier ``data/ui_runs/<id>/`` :
- ``meta.json``    : source, cas, modèle, date de début ;
- ``issue.txt``    : texte de l'issue tel que soumis (modifiable avant le lancement) ;
- ``events.jsonl`` : journal d'événements du pipeline (``autodebug.events``) ;
- ``llm.jsonl``    : journal des appels LLM (format de ``llm.py``, rejouable par ``ReplayClient``) ;
- ``rapport.md`` / ``rapport.json`` : écrits à la fin.

L'état affiché est toujours recalculé à partir de ``events.jsonl`` (``fold``) : le direct, le
rapport et la relecture (U3) lisent la même source.

Bugs jouets : seuls ``issue.txt`` et ``repo/`` d'un cas sont lus. Le dossier ``oracle/`` (patch de
référence) n'est jamais ouvert par l'interface (testé).
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from autodebug.config import DATA_DIR, REPO_ROOT
from autodebug.events import AnalysisCancelled, EventEmitter, read_events, sanitize

RUNS_DIR = DATA_DIR / "ui_runs"
TOYBUGS_DIR = REPO_ROOT / "tests" / "fixtures" / "toybugs"
LLM_URL = "http://127.0.0.1:8080"

# Étapes affichées : (clé du pipeline, clé d'interface, libellé)
UI_STEPS = [
    ("ingest", "lire", "Lire"),
    ("index", "indexer", "Indexer"),
    ("reproduce", "reproduire", "Reproduire"),
    ("localize", "localiser", "Localiser"),
    ("explain", "expliquer", "Expliquer"),
    ("generate_patches", "generer", "Générer"),
    ("validate", "valider", "Valider"),
    ("select", "choisir", "Choisir"),
]
PIPE_TO_UI = {p: u for p, u, _ in UI_STEPS}
STATUS_LABELS = {
    "en_cours": "En cours",
    "termine": "Terminée",
    "abandonne": "Abandonnée",
    "arrete": "Arrêtée",
    "erreur": "Erreur",
}


# ---------- bugs jouets ----------


def toy_cases(root: Path = TOYBUGS_DIR) -> list[dict[str, str]]:
    """Cas jouets disponibles : nom, titre et texte de l'issue (jamais l'oracle)."""
    cases = []
    for case in sorted(p for p in root.iterdir() if p.is_dir()):
        issue = case / "issue.txt"
        if not issue.is_file() or not (case / "repo").is_dir():
            continue
        text = issue.read_text(encoding="utf-8")
        first = text.strip().splitlines()[0] if text.strip() else case.name
        title = first.split(":", 1)[1].strip() if first.lower().startswith("titre") else first
        cases.append({"name": case.name, "title": title, "issue": text})
    return cases


# ---------- état d'une analyse (repli des événements) ----------


def _empty_state() -> dict[str, Any]:
    return {
        "steps": {
            u: {"key": u, "label": label, "state": "wait", "seconds": 0.0, "runs": 0}
            for _, u, label in UI_STEPS
        },
        "status": "en_cours",
        "meta": {},
        "issue": "",
        "repro_attempts": [],
        "repro_ok": None,
        "candidates": [],
        "localize": {},
        "cause": None,
        "explain_error": None,
        "patches": [],
        "selected": None,
        "select_reason": None,
        "statut_patch": None,
        "log": [],
        "error": None,
        "started": None,
        "ended": None,
        "last_seq": 0,
        "current": None,
        "index_summary": None,
        "stopping": False,
        "total_seconds": None,
    }


def fold(events: list[dict[str, Any]]) -> dict[str, Any]:
    """État d'affichage d'une analyse, recalculé à partir de ses événements."""
    st = _empty_state()
    outcome: dict[str, bool] = {}  # résultat de l'exécution en cours de chaque étape
    series = 0  # appels successifs de l'étape « reproduire » par le graphe
    for ev in events:
        kind = ev.get("kind")
        st["last_seq"] = ev.get("seq", st["last_seq"])
        if kind == "run_start":
            st["meta"] = {k: v for k, v in ev.items() if k not in {"seq", "kind", "issue"}}
            st["issue"] = ev.get("issue", "")
            st["started"] = ev.get("ts")
        elif kind == "step_start":
            ui = PIPE_TO_UI.get(ev.get("step", ""))
            if ui:
                step = st["steps"][ui]
                step["state"] = "run"
                step["runs"] += 1
                st["current"] = ui
                outcome.pop(ui, None)
                if ui == "reproduire":
                    series += 1
        elif kind == "step_end":
            ui = PIPE_TO_UI.get(ev.get("step", ""))
            if ui:
                step = st["steps"][ui]
                step["seconds"] = round(step["seconds"] + float(ev.get("seconds") or 0), 3)
                step["state"] = "done" if outcome.get(ui, True) else "fail"
                if st["current"] == ui:
                    st["current"] = None
        elif kind == "repro_attempt":
            st["repro_attempts"].append({**_strip(ev), "series": series})
        elif kind == "repro_result":
            outcome["reproduire"] = bool(ev.get("ok"))
            st["repro_ok"] = bool(ev.get("ok"))
        elif kind == "localize_result":
            st["candidates"] = ev.get("candidates") or []
            st["localize"] = {k: ev.get(k) for k in ("failed", "passed", "sbfl", "fallback")}
            outcome["localiser"] = bool(st["candidates"])
        elif kind == "explain_result":
            st["cause"] = ev.get("cause")
            st["explain_error"] = ev.get("erreur")
            outcome["expliquer"] = ev.get("cause") is not None
        elif kind == "patches":
            for p in ev.get("patches") or []:
                st["patches"].append({**p, "round": ev.get("round"), "validation": None})
            outcome["generer"] = bool(ev.get("patches"))
        elif kind == "validation":
            for p in st["patches"]:
                if p["name"] == ev.get("name"):
                    p["validation"] = _strip(ev)
            good = ev.get("passes_repro") and ev.get("passes_regression")
            outcome["valider"] = outcome.get("valider", False) or bool(good)
        elif kind == "select":
            st["selected"] = ev.get("selected")
            st["select_reason"] = ev.get("reason")
            st["statut_patch"] = ev.get("statut_patch")
            step = st["steps"]["choisir"]
            step["state"] = "done" if ev.get("selected") else "fail"
            step["runs"] += 1
        elif kind == "log":
            text = ev.get("text", "")
            st["log"].append({"seq": ev.get("seq"), "ts": ev.get("ts"), "text": text})
            if text.startswith("index:"):
                st["index_summary"] = text
        elif kind == "error":
            st["error"] = ev.get("message")
            st["log"].append(
                {"seq": ev.get("seq"), "ts": ev.get("ts"), "text": f"erreur : {ev.get('message')}"}
            )
        elif kind == "stop_requested":
            st["stopping"] = True
            st["log"].append(
                {
                    "seq": ev.get("seq"),
                    "ts": ev.get("ts"),
                    "text": "arrêt demandé par l'utilisateur",
                }
            )
        elif kind == "run_end":
            st["stopping"] = False
            st["status"] = ev.get("status", "termine")
            st["ended"] = ev.get("ts")
            if ev.get("statut_patch"):
                st["statut_patch"] = ev["statut_patch"]
            for step in st["steps"].values():
                if step["state"] == "run":  # interrompue par l'arrêt ou une erreur
                    step["state"] = "fail"
            st["current"] = None
    for p in st["patches"]:
        p["selected"] = p["name"] == st["selected"]
    _enrich(st)
    st["verdict"] = verdict(st)
    return st


# ---------- présentation : scores relatifs, groupes de patchs, preuve ----------

PATCH_KINDS = {
    "greedy": ("glouton", "température 0"),
    "sample": ("échantillonné", "température 0,7"),
}
_ASSERT_EQ = re.compile(r"^E\s+assert (.+?) == (.+?)\s*$", re.MULTILINE)


def expected_obtained(output: str) -> dict[str, str] | None:
    """Valeurs de la première assertion « assert obtenu == attendu » d'une sortie pytest.

    Convention de lecture : le côté gauche est ce que le code a produit, le côté droit ce que le
    test attend. C'est une lecture de l'assertion, pas une vérité : à présenter comme telle.
    """
    m = _ASSERT_EQ.search(output or "")
    if not m:
        return None
    return {"obtenu": m.group(1)[:240], "attendu": m.group(2)[:240]}


def _seconds_between(start: str | None, end: str | None) -> float | None:
    from autodebug.ui.fmt import to_datetime

    a, b = to_datetime(start), to_datetime(end)
    if a is None or b is None:
        return None
    return round((b - a).total_seconds(), 1)


def _patch_signature(patch: dict[str, Any]) -> tuple:
    return tuple(
        (e.get("file"), e.get("search"), e.get("replace")) for e in patch.get("edits") or []
    )


def _enrich(st: dict[str, Any]) -> None:
    """Champs d'affichage calculés à partir des événements (aucune donnée nouvelle)."""
    cands = st["candidates"]
    top = max((c.get("score") or 0 for c in cands), default=0)
    for c in cands:
        c["rel"] = round(100 * (c.get("score") or 0) / top) if top else 0
    for a in st["repro_attempts"]:
        a["valeurs"] = expected_obtained(a.get("output") or "")
    # patchs identiques regroupés : une carte, plusieurs noms
    groups: list[dict[str, Any]] = []
    by_sig: dict[tuple, dict[str, Any]] = {}
    for p in st["patches"]:
        sig = _patch_signature(p)
        kind = p["name"].split("-", 1)[0]
        label, temp = PATCH_KINDS.get(kind, (kind, ""))
        entry = {"name": p["name"], "label": label, "temp": temp}
        if sig in by_sig:
            g = by_sig[sig]
            g["members"].append(entry)
            g["selected"] = g["selected"] or p["selected"]
            continue
        g = {
            "letter": chr(ord("A") + len(groups)),
            "members": [entry],
            "round": p.get("round"),
            "edits": p.get("edits") or [],
            "validation": p.get("validation"),
            "selected": p["selected"],
        }
        by_sig[sig] = g
        groups.append(g)
    st["patch_groups"] = groups
    st["total_seconds"] = _seconds_between(st["started"], st["ended"])
    # plage de lignes de la fonction désignée par l'explication (cohérente avec le classement)
    st["cause_range"] = None
    cause = st.get("cause")
    if cause:
        for c in cands:
            same = c.get("file") == cause.get("file")
            if (
                same
                and str(c.get("symbol", "")).split(".")[-1]
                == str(cause.get("symbol", "")).split(".")[-1]
            ):
                st["cause_range"] = (c.get("line"), c.get("end_line"))
                break
    # preuve de la correction : le test qui échouait avant passe après le patch retenu
    chosen = next((g for g in groups if g["selected"]), None)
    accepted = next((a for a in reversed(st["repro_attempts"]) if a.get("ok")), None)
    st["proof"] = None
    if chosen and accepted and chosen["validation"]:
        v = chosen["validation"]
        st["proof"] = {
            "file": accepted.get("file"),
            "avant": accepted.get("valeurs"),
            "avant_sortie": accepted.get("output"),
            "apres_ok": bool(v.get("passes_repro")),
            "apres_sortie": v.get("repro_output") or "",
            "regression_ok": bool(v.get("passes_regression")),
            "tests": v.get("tests") or [],
            "detail": v.get("detail"),
            "groupe": chosen["letter"],
        }


def _strip(ev: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in ev.items() if k not in {"seq", "kind"}}


def verdict(st: dict[str, Any]) -> str:
    """VÉRIFIÉ / NON VÉRIFIÉ / AUCUN PATCH, d'après le statut du patch donné par le pipeline."""
    statut = st.get("statut_patch") or ""
    if not st.get("selected"):
        return "AUCUN PATCH"
    if statut.startswith("vérifié"):
        return "VÉRIFIÉ"
    return "NON VÉRIFIÉ"


# ---------- rapport ----------


def report_json(st: dict[str, Any], run_id: str) -> dict[str, Any]:
    accepted = next((a for a in reversed(st["repro_attempts"]) if a.get("ok")), None)
    chosen = next((p for p in st["patches"] if p.get("selected")), None)
    return sanitize(
        {
            "analyse": run_id,
            "source": st["meta"],
            "statut_analyse": st["status"],
            "verdict": st["verdict"],
            "statut_patch": st["statut_patch"],
            "debut": st["started"],
            "fin": st["ended"],
            "issue": st["issue"],
            "bug_prouve": bool(st["repro_ok"]),
            "test_de_reproduction": accepted,
            "essais_de_reproduction": len(st["repro_attempts"]),
            "candidats": st["candidates"],
            "cause": st["cause"],
            "patch_retenu": chosen,
            "preuve_de_la_correction": st.get("proof"),
            "groupes_de_patchs": [
                {
                    "candidats": [m["name"] for m in g["members"]],
                    "identiques": len(g["members"]) > 1,
                    "retenu": g["selected"],
                }
                for g in st.get("patch_groups", [])
            ],
            "duree_totale_secondes": st.get("total_seconds"),
            "raison_du_choix": st["select_reason"],
            "patchs": st["patches"],
            "etapes": {
                k: {"etat": v["state"], "secondes": v["seconds"]} for k, v in st["steps"].items()
            },
            "erreur": st["error"],
        }
    )


def report_markdown(st: dict[str, Any], run_id: str) -> str:
    meta = st["meta"]
    lines = [
        f"# Rapport d'analyse — {meta.get('case', run_id)}",
        "",
        f"- Analyse : `{run_id}`",
        f"- Modèle : {meta.get('model', 'non renseigné')}",
        f"- Statut de l'analyse : {STATUS_LABELS.get(st['status'], st['status'])}",
        f"- **Verdict : {st['verdict']}**"
        + (f" ({st['statut_patch']})" if st["statut_patch"] else ""),
        "",
        "## Issue",
        "",
        *[f"> {ln}" if ln else ">" for ln in st["issue"].strip().splitlines()],
        "",
        "## Bug prouvé",
        "",
    ]
    accepted = next((a for a in reversed(st["repro_attempts"]) if a.get("ok")), None)
    if accepted:
        lines += [
            f"Oui : le test `{accepted.get('file')}` échoue sur le code d'origine "
            f"({accepted.get('raison')}), essai {accepted.get('attempt')}.",
            "",
            "```python",
            (accepted.get("code") or "").rstrip(),
            "```",
            "",
        ]
    else:
        lines += [
            f"Non : aucun test de reproduction valide ({len(st['repro_attempts'])} essais).",
            "",
        ]
    lines += ["## Emplacement et cause", ""]
    cause = st["cause"]
    if cause:
        lines += [
            f"- Emplacement : `{cause.get('file')}:{cause.get('line')}` ({cause.get('symbol')})",
            f"- Cause : {cause.get('cause')}",
        ]
        for e in cause.get("evidence") or []:
            lines.append(f"  - preuve : `{e.get('file')}:{e.get('line')}` — {e.get('note')}")
    else:
        lines.append("Non déterminée.")
    lines += ["", "## Patch", ""]
    chosen = next((p for p in st["patches"] if p.get("selected")), None)
    if chosen:
        lines += [f"Patch retenu : `{chosen['name']}` — {st['select_reason']}.", ""]
        for e in chosen.get("edits") or []:
            lines += ["```diff", (e.get("diff") or "").rstrip(), "```", ""]
    else:
        lines += [f"Aucun patch retenu ({len(st['patches'])} candidat(s) générés).", ""]
    proof = st.get("proof")
    if proof:
        lines += ["## Preuve de la correction", ""]
        lines.append(
            f"- Avant le patch : le test `{proof['file']}` échoue"
            + (
                f" (obtenu `{proof['avant']['obtenu']}`, attendu `{proof['avant']['attendu']}`)"
                if proof.get("avant")
                else ""
            )
            + "."
        )
        lines.append(
            f"- Après le candidat {proof['groupe']} : le même test "
            + ("passe." if proof["apres_ok"] else "échoue encore.")
        )
        lines.append(
            "- Non-régression : "
            + ("tests existants verts" if proof["regression_ok"] else "tests existants en échec")
            + (f" ({', '.join(proof['tests'])})." if proof["tests"] else " (aucun test associé).")
        )
        lines.append("")
    lines += ["## Durée des étapes", ""]
    if st.get("total_seconds") is not None:
        lines += [f"Durée totale : {st['total_seconds']:.1f} s.", ""]
    for step in st["steps"].values():
        if step["runs"]:
            lines.append(f"- {step['label']} : {step['seconds']:.1f} s")
    return "\n".join(lines) + "\n"


# ---------- exécution ----------


@dataclass
class Run:
    id: str
    dir: Path
    cancel: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    emitter: EventEmitter | None = None

    @property
    def events_path(self) -> Path:
        return self.dir / "events.jsonl"

    def alive(self) -> bool:
        return self.thread is not None and self.thread.is_alive()


def run_dir(run_id: str, root: Path | None = None) -> Path | None:
    """Dossier d'une analyse ; None si l'identifiant n'est pas sûr ou n'existe pas."""
    root = root or RUNS_DIR
    if not run_id or any(c not in "0123456789abcdefghijklmnopqrstuvwxyz_-" for c in run_id):
        return None
    path = root / run_id
    return path if path.is_dir() else None


def load_state(path: Path) -> dict[str, Any]:
    return fold(read_events(path / "events.jsonl"))


def list_runs(root: Path | None = None) -> list[str]:
    root = root or RUNS_DIR
    if not root.is_dir():
        return []
    return sorted((p.name for p in root.iterdir() if (p / "events.jsonl").is_file()), reverse=True)


class RunManager:
    """Une seule analyse à la fois (le GPU ne sert qu'un modèle)."""

    def __init__(self, root: Path | None = None, worker=None) -> None:
        self.root = root or RUNS_DIR
        self._lock = threading.Lock()
        self.runs: dict[str, Run] = {}
        self._worker = worker or _toy_worker
        self._explicit_worker = worker is not None

    def active(self) -> Run | None:
        return next((r for r in self.runs.values() if r.alive()), None)

    def start_toy(self, case: str, issue: str, model: str) -> tuple[Run | None, str]:
        cases = {c["name"]: c for c in toy_cases()}
        if case not in cases:
            return None, f"cas jouet inconnu : {case}"
        if not issue.strip():
            return None, "le texte de l'issue est vide"
        with self._lock:
            if self.active() is not None:
                return None, "une analyse est déjà en cours : attendez sa fin ou arrêtez-la"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            run_id = f"{stamp}-{case}".lower().replace(".", "-")
            path = self.root / run_id
            path.mkdir(parents=True, exist_ok=False)
            (path / "issue.txt").write_text(issue, encoding="utf-8", newline="\n")
            meta = {"source": "toy", "case": case, "model": model, "id": run_id}
            (path / "meta.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8", newline="\n"
            )
            run = Run(run_id, path)
            emitter = EventEmitter(run.events_path, cancel=run.cancel)
            run.emitter = emitter
            emitter("run_start", source="toy", case=case, model=model, issue=issue)
            run.thread = threading.Thread(
                target=self._worker,
                args=(run, TOYBUGS_DIR / case, model, emitter),
                name=f"analyse-{run_id}",
                daemon=True,
            )
            self.runs[run_id] = run
            run.thread.start()
            return run, ""

    def start_repo(
        self,
        repo: Path,
        issue: str,
        model: str,
        *,
        source: str = "local",
        url: str | None = None,
        ref: str | None = None,
    ) -> tuple[Run | None, str]:
        """Analyse d'un dossier local ou d'un lien GitHub déjà cloné en dossier local."""
        if source not in {"local", "github"}:
            return None, f"source inconnue : {source}"
        if not repo.is_dir():
            return None, f"dossier introuvable : {repo}"
        if not issue.strip():
            return None, "le texte de l'issue est vide"
        with self._lock:
            if self.active() is not None:
                return None, "une analyse est déjà en cours : attendez sa fin ou arrêtez-la"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            slug = re.sub(r"[^a-z0-9-]", "-", repo.name.lower())[:40]
            run_id = f"{stamp}-{slug}"
            path = self.root / run_id
            path.mkdir(parents=True, exist_ok=False)
            (path / "issue.txt").write_text(issue, encoding="utf-8", newline="\n")
            meta = {
                "source": source,
                "repo": str(repo),
                "url": url,
                "ref": ref,
                "model": model,
                "id": run_id,
            }
            (path / "meta.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8", newline="\n"
            )
            run = Run(run_id, path)
            emitter = EventEmitter(run.events_path, cancel=run.cancel)
            run.emitter = emitter
            emitter("run_start", source=source, model=model, issue=issue, repo=str(repo))
            worker = self._worker if self._explicit_worker else _repo_worker
            run.thread = threading.Thread(
                target=worker,
                args=(run, repo, model, emitter),
                name=f"analyse-{run_id}",
                daemon=True,
            )
            self.runs[run_id] = run
            run.thread.start()
            return run, ""

    def stop(self, run_id: str) -> bool:
        run = self.runs.get(run_id)
        if run is None or not run.alive():
            return False
        if run.emitter is not None and not run.cancel.is_set():
            run.emitter("stop_requested")  # avant le drapeau : l'émetteur refuse ensuite
        run.cancel.set()
        return True


def _finish(run: Run, emitter: EventEmitter, status: str, statut_patch: str | None = None) -> None:
    """Événement de fin, puis rapport (Markdown et JSON) recalculé à partir du journal complet."""
    emitter("run_end", status=status, statut_patch=statut_patch)
    st = load_state(run.dir)
    (run.dir / "rapport.json").write_text(
        json.dumps(report_json(st, run.id), ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )
    (run.dir / "rapport.md").write_text(report_markdown(st, run.id), encoding="utf-8", newline="\n")


def _toy_worker(run: Run, case_dir: Path, model: str, emitter: EventEmitter) -> None:
    """Analyse d'un bug jouet : bac à sable local (copie temporaire du dépôt), LLM local."""
    from autodebug.llm import LLMClient, LLMConfig
    from autodebug.pipeline import run_case

    llm = LLMClient(
        LLMConfig(base_url=LLM_URL, model=model, max_tokens=1500, timeout_s=900),
        log_path=run.dir / "llm.jsonl",
    )
    try:
        if not llm.health():
            emitter("error", message=f"llama-server ne répond pas sur {LLM_URL}")
            _finish(run, emitter, "erreur")
            return
        final, _steps = run_case(
            case_dir, llm, repo=case_dir / "repo", issue_file=run.dir / "issue.txt", emitter=emitter
        )
        _finish(run, emitter, str(final.get("status") or "termine"), final.get("statut_patch"))
    except AnalysisCancelled:
        _finish(run, emitter, "arrete")
    except Exception as exc:  # l'interface doit toujours voir une fin d'analyse
        emitter("error", message=f"{type(exc).__name__} : {exc}")
        _finish(run, emitter, "erreur")


def _repo_worker(run: Run, repo: Path, model: str, emitter: EventEmitter) -> None:
    """Analyse d'un dossier local ou cloné : même pipeline, sans oracle ni patch de référence."""
    from autodebug.llm import LLMClient, LLMConfig
    from autodebug.pipeline import run_case

    llm = LLMClient(
        LLMConfig(base_url=LLM_URL, model=model, max_tokens=1500, timeout_s=900),
        log_path=run.dir / "llm.jsonl",
    )
    try:
        if not llm.health():
            emitter("error", message=f"llama-server ne répond pas sur {LLM_URL}")
            _finish(run, emitter, "erreur")
            return
        final, _steps = run_case(
            run.dir, llm, repo=repo, issue_file=run.dir / "issue.txt", emitter=emitter
        )
        _finish(run, emitter, str(final.get("status") or "termine"), final.get("statut_patch"))
    except AnalysisCancelled:
        _finish(run, emitter, "arrete")
    except Exception as exc:
        emitter("error", message=f"{type(exc).__name__} : {exc}")
        _finish(run, emitter, "erreur")
