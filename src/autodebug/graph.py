"""Pipeline LangGraph : ingest_issue -> index_repo -> reproduce -> localize -> explain
-> generate_patches -> validate -> select -> report, avec boucles bornées.

Bornes (constantes ci-dessous) :
- reproduce : au plus MAX_REPRO_ATTEMPTS essais, sinon abandon ;
- generate_patches / validate : au plus MAX_PATCH_ROUNDS tours, sinon abandon ;
- relocalisation : une seule fois (MAX_RELOCALIZATIONS), si l'explication est absente.

Les étapes lourdes (index, LLM, sandbox) sont injectées via l'interface ``Steps`` : ce module
ne contient que l'orchestration. Une implémentation réelle viendra avec K3 à K6.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

MAX_REPRO_ATTEMPTS = 3
MAX_PATCH_ROUNDS = 2
MAX_RELOCALIZATIONS = 1


@dataclass(frozen=True)
class ReproResult:
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class Candidate:
    file: str
    symbol: str
    score: float


@dataclass(frozen=True)
class Patch:
    name: str
    edits: tuple[tuple[str, str, str], ...] = ()  # (fichier, SEARCH, REPLACE)


@dataclass(frozen=True)
class Validation:
    patch: str
    passes_repro: bool
    passes_regression: bool


class Steps(Protocol):
    """Interface des étapes lourdes. Les tests fournissent un faux ; K3 a K6 fourniront le reel."""

    def index(self, repo_path: str) -> None: ...

    def reproduce(self, state: GraphState) -> ReproResult: ...

    def localize(self, state: GraphState) -> list[Candidate]: ...

    def explain(self, state: GraphState) -> dict[str, Any] | None: ...

    # Facultatif : ``localize_fallback(state) -> list[Candidate]``, appelé quand la reproduction
    # échoue (F3). Les étapes qui ne l'ont pas gardent l'ancien comportement (abandon direct).

    def generate_patches(self, state: GraphState) -> list[Patch]: ...

    def validate(self, state: GraphState, patches: list[Patch]) -> list[Validation]: ...


class GraphState(TypedDict, total=False):
    issue_text: str
    repo_path: str
    repro_attempts: int
    repro_ok: bool
    repro_detail: str
    candidates: list[Candidate]
    relocalizations: int
    root_cause: dict[str, Any] | None
    patch_rounds: int
    patches: list[Patch]
    validations: list[Validation]
    selected: str | None
    status: str  # "en_cours" | "termine" | "abandonne"
    log: list[str]


def _log(state: GraphState, message: str) -> list[str]:
    return [*state.get("log", []), message]


def build_graph(steps: Steps):
    """Construit et compile le graphe autour des étapes injectées."""

    def ingest_issue(state: GraphState) -> dict[str, Any]:
        return {
            "repro_attempts": 0,
            "relocalizations": 0,
            "patch_rounds": 0,
            "status": "en_cours",
            "selected": None,
            "log": _log(state, "ingest_issue"),
        }

    def index_repo(state: GraphState) -> dict[str, Any]:
        steps.index(state["repo_path"])
        return {"log": _log(state, "index_repo")}

    def reproduce(state: GraphState) -> dict[str, Any]:
        result = steps.reproduce(state)
        attempts = state.get("repro_attempts", 0) + 1
        return {
            "repro_attempts": attempts,
            "repro_ok": result.ok,
            "repro_detail": result.detail,
            "log": _log(state, f"reproduce essai {attempts}: {'ok' if result.ok else 'echec'}"),
        }

    def localize(state: GraphState) -> dict[str, Any]:
        return {
            "candidates": steps.localize(state),
            "log": _log(state, f"localize (relocalisations={state.get('relocalizations', 0)})"),
        }

    def explain(state: GraphState) -> dict[str, Any]:
        cause = steps.explain(state)
        return {"root_cause": cause, "log": _log(state, f"explain: {'ok' if cause else 'vide'}")}

    def localize_fallback(state: GraphState) -> dict[str, Any]:
        return {
            "candidates": steps.localize_fallback(state),  # type: ignore[attr-defined]
            "log": _log(state, "localize (secours, reproduction échouée)"),
        }

    def relocalize(state: GraphState) -> dict[str, Any]:
        return {
            "relocalizations": state.get("relocalizations", 0) + 1,
            "log": _log(state, "relocalisation"),
        }

    def generate_patches(state: GraphState) -> dict[str, Any]:
        rounds = state.get("patch_rounds", 0) + 1
        return {
            "patches": steps.generate_patches(state),
            "patch_rounds": rounds,
            "log": _log(state, f"generate_patches tour {rounds}"),
        }

    def validate(state: GraphState) -> dict[str, Any]:
        results = steps.validate(state, state.get("patches", []))
        return {"validations": results, "log": _log(state, f"validate: {len(results)} candidats")}

    def select(state: GraphState) -> dict[str, Any]:
        good = [v for v in state.get("validations", []) if v.passes_repro and v.passes_regression]
        chosen = good[0].patch if good else None
        return {"selected": chosen, "log": _log(state, f"select: {chosen or 'aucun'}")}

    def abandon(state: GraphState) -> dict[str, Any]:
        return {"status": "abandonne", "log": _log(state, "abandon")}

    def report(state: GraphState) -> dict[str, Any]:
        status = state.get("status")
        if status != "abandonne":
            status = "termine"
        return {"status": status, "log": _log(state, f"report: {status}")}

    # ---------- routeurs (arêtes conditionnelles, toutes bornées) ----------

    def after_reproduce(state: GraphState) -> str:
        if state.get("repro_ok"):
            return "localize"
        if state.get("repro_attempts", 0) < MAX_REPRO_ATTEMPTS:
            return "reproduce"
        return (
            "localize_fallback"
            if callable(getattr(steps, "localize_fallback", None))
            else "abandon"
        )

    def after_explain(state: GraphState) -> str:
        if state.get("root_cause"):
            return "generate_patches"
        if state.get("relocalizations", 0) < MAX_RELOCALIZATIONS:
            return "relocalize"
        return "abandon"

    def after_validate(state: GraphState) -> str:
        if any(v.passes_repro and v.passes_regression for v in state.get("validations", [])):
            return "select"
        if state.get("patch_rounds", 0) < MAX_PATCH_ROUNDS:
            return "generate_patches"
        return "abandon"

    g = StateGraph(GraphState)
    g.add_node("ingest_issue", ingest_issue)
    g.add_node("index_repo", index_repo)
    g.add_node("reproduce", reproduce)
    g.add_node("localize", localize)
    g.add_node("explain", explain)
    g.add_node("localize_fallback", localize_fallback)
    g.add_node("relocalize", relocalize)
    g.add_node("generate_patches", generate_patches)
    g.add_node("validate", validate)
    g.add_node("select", select)
    g.add_node("abandon", abandon)
    g.add_node("report", report)

    g.add_edge(START, "ingest_issue")
    g.add_edge("ingest_issue", "index_repo")
    g.add_edge("index_repo", "reproduce")
    g.add_conditional_edges(
        "reproduce",
        after_reproduce,
        {
            "localize": "localize",
            "reproduce": "reproduce",
            "abandon": "abandon",
            "localize_fallback": "localize_fallback",
        },
    )
    g.add_edge("localize_fallback", "abandon")
    g.add_edge("localize", "explain")
    g.add_conditional_edges(
        "explain",
        after_explain,
        {"generate_patches": "generate_patches", "relocalize": "relocalize", "abandon": "abandon"},
    )
    g.add_edge("relocalize", "localize")
    g.add_edge("generate_patches", "validate")
    g.add_conditional_edges(
        "validate",
        after_validate,
        {"select": "select", "generate_patches": "generate_patches", "abandon": "abandon"},
    )
    g.add_edge("select", "report")
    g.add_edge("abandon", "report")
    g.add_edge("report", END)
    return g.compile()


@dataclass
class FakeSteps:
    """Faux pipeline pour les tests : chaque étape suit une liste de résultats scénarisés."""

    repro_results: list[bool] = field(default_factory=lambda: [True])
    explain_results: list[bool] = field(default_factory=lambda: [True])
    validation_results: list[list[bool]] = field(default_factory=lambda: [[True]])
    calls: list[str] = field(default_factory=list)

    def index(self, repo_path: str) -> None:
        self.calls.append("index")

    def reproduce(self, state: GraphState) -> ReproResult:
        self.calls.append("reproduce")
        ok = self.repro_results.pop(0) if self.repro_results else False
        return ReproResult(ok=ok, detail="faux")

    def localize(self, state: GraphState) -> list[Candidate]:
        self.calls.append("localize")
        return [Candidate(file="pkg/mod.py", symbol="f", score=1.0)]

    def explain(self, state: GraphState) -> dict[str, Any] | None:
        self.calls.append("explain")
        ok = self.explain_results.pop(0) if self.explain_results else False
        return {"cause": "faux", "fichier": "pkg/mod.py"} if ok else None

    def generate_patches(self, state: GraphState) -> list[Patch]:
        self.calls.append("generate_patches")
        return [Patch(name=f"p{len(self.calls)}")]

    def validate(self, state: GraphState, patches: list[Patch]) -> list[Validation]:
        self.calls.append("validate")
        outcome = self.validation_results.pop(0) if self.validation_results else [False]
        return [
            Validation(patch=p.name, passes_repro=ok, passes_regression=ok)
            for p, ok in zip(patches, outcome, strict=False)
        ]
