"""Pipeline réel : implémentation de l'interface Steps (K2) avec LLM (K3), bac à sable (K4),
localisation (localize.py) et validation (K6). Mode --replay : même pipeline, réponses du journal.

Oracle de reproduction (rappel de CRITERES.md) : le test doit échouer avec une AssertionError,
et non sur ImportError / ModuleNotFoundError / SyntaxError / NameError / erreur de collecte.
"""

from __future__ import annotations

import functools
import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from autodebug.graph import Candidate as GCandidate
from autodebug.graph import GraphState, Patch, ReproResult, Validation, build_graph
from autodebug.indexer import RepoIndex
from autodebug.llm import LLMClient, LLMError
from autodebug.localize import fuse_candidates, load_coverage, parse_frames, parse_test_results
from autodebug.repair import generate_candidates, validate_patch
from autodebug.sandbox import LocalSandbox
from autodebug.schemas import ReproTest, RootCause

BAD_REPRO_MARKERS = (
    "ImportError",
    "ModuleNotFoundError",
    "SyntaxError",
    "NameError",
    "collected 0 items",
    "errors during collection",
    "no tests ran",
)
CODE_EXCERPT_LINES = 40


def classify_repro(output: str, returncode: int | None) -> tuple[bool, str]:
    """Critère v1 (conservé pour la traçabilité des résultats antérieurs) :
    ok = le test échoue sur une AssertionError, sans erreur d'import/syntaxe. Remplacé par v2."""
    if returncode == 0:
        return False, "le test passe sur le code bogué"
    for marker in BAD_REPRO_MARKERS:
        if marker in output:
            return False, f"échec non pertinent : {marker}"
    # pytest réécrit les assert simples : « E   assert x == y », sans le mot AssertionError.
    is_assertion = (
        "AssertionError" in output
        or re.search(r"^E\s+assert ", output, re.MULTILINE) is not None
        or re.search(r"^FAILED .* - assert ", output, re.MULTILINE) is not None
    )
    if not is_assertion:
        return False, "échec sans assertion"
    return True, "échec sur une assertion, sur le code bogué"


TEST_ERROR_MARKERS = (
    "ImportError",
    "ModuleNotFoundError",
    "SyntaxError",
    "NameError",
    "fixture '",
    "collected 0 items",
    "errors during collection",
    "no tests ran",
)


def classify_repro_v2(
    output: str, returncode: int | None, frames: list[tuple[str, int]]
) -> tuple[bool, str]:
    """Critère v2 (CRITERES.md, section v2) :
    - valide si le test échoue sur une assertion (AssertionError ou « assert x == y » réécrit) ;
    - valide si l'exception est levée dans du code NON-test (dernière trame hors tests/) ;
    - invalide si l'erreur vient du test lui-même (import, syntaxe, nom, fixture, collecte).
    """
    from autodebug.indexer.symbols import is_test_path

    if returncode == 0:
        return False, "le test passe sur le code bogué"
    for marker in TEST_ERROR_MARKERS:
        if marker in output:
            return False, f"erreur du test lui-même : {marker}"
    is_assertion = (
        "AssertionError" in output
        or re.search(r"^E\s+assert ", output, re.MULTILINE) is not None
        or re.search(r"^FAILED .* - assert ", output, re.MULTILINE) is not None
    )
    if is_assertion:
        return True, "échec sur une assertion"
    if frames and not is_test_path(frames[-1][0]):
        return True, "exception levée dans le code non-test"
    return False, "erreur levée par le test lui-même"


class ReplayClient:
    """Même interface que LLMClient.generate, sans serveur : rejoue les réponses journalisées."""

    def __init__(self, journal: Path) -> None:
        self.records = [
            json.loads(x) for x in Path(journal).read_text(encoding="utf-8").splitlines()
        ]
        self.position: dict[str, int] = {}

    def generate(self, node: str, model: type[BaseModel], variables=None, *, temperature=None):
        start = self.position.get(node, 0)
        for idx in range(start, len(self.records)):
            rec = self.records[idx]
            if rec["node"] == node and rec["ok"]:
                self.position[node] = idx + 1
                return model.model_validate_json(rec["response"])
        raise LLMError(f"journal épuisé pour le nœud {node}")


@dataclass
class RunTimings:
    per_step: dict[str, float] = field(default_factory=dict)
    calls: dict[str, int] = field(default_factory=dict)

    def add(self, step: str, seconds: float) -> None:
        self.per_step[step] = round(self.per_step.get(step, 0.0) + seconds, 3)
        self.calls[step] = self.calls.get(step, 0) + 1


def _excerpt(path: Path, limit: int = CODE_EXCERPT_LINES) -> str:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[:limit])


class RealSteps:
    """Étapes réelles. État interne : index, test de reproduction retenu, dernière localisation."""

    def __init__(
        self,
        repo: Path,
        llm: LLMClient | ReplayClient,
        *,
        sandbox_timeout: float = 180.0,
        python: str | None = None,
    ):
        self.repo = Path(repo)
        self.llm = llm
        self.timeout = sandbox_timeout
        self.python = python  # interpréteur des bacs à sable (venv du dépôt évalué)
        self.idx: RepoIndex | None = None
        self.repro_file: str | None = None
        self.repro_code: str | None = None
        self.last_frames: list[tuple[str, int]] = []
        self.timings = RunTimings()
        self.events: list[str] = []
        self.ranked: list[Any] = []

    # ---- utilitaires ----

    def _existing_tests(self) -> list[str]:
        tests = sorted(
            p.relative_to(self.repo).as_posix() for p in (self.repo / "tests").glob("test_*.py")
        )
        return [t for t in tests if t != self.repro_file]

    def _timed(self, step: str, fn, *args, **kwargs):
        started = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            self.timings.add(step, time.perf_counter() - started)

    def _context_for_llm(self, issue: str) -> str:
        assert self.idx is not None
        parts = []
        for sym, _ in self.idx.search(issue, k=3):
            parts.append(f"# {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:1200]}")
        return "\n\n".join(parts)

    # ---- étapes (interface Steps) ----

    def index_repo(self, repo_path: str) -> None:
        def build() -> None:
            self.idx = RepoIndex(Path(repo_path), exclude_tests=True)
            stats = self.idx.build()
            self.events.append(
                f"index: {stats.files} fichiers, {stats.symbols} symboles, {stats.seconds} s"
            )

        self._timed("index", build)

    def index(self, repo_path: str) -> None:
        self.index_repo(repo_path)

    def reproduce(self, state: GraphState) -> ReproResult:
        def run() -> ReproResult:
            try:
                test = self.llm.generate(
                    "reproduce",
                    ReproTest,
                    {
                        "issue": state["issue_text"],
                        "context": self._context_for_llm(state["issue_text"]),
                    },
                )
            except LLMError as exc:
                self.events.append(f"reproduce: échec LLM ({str(exc)[:160]})")
                return ReproResult(ok=False, detail="sortie LLM invalide")
            with LocalSandbox(self.repo, python=self.python, timeout_s=self.timeout) as sbx:
                sbx.write(test.file, test.code)
                res = sbx.run(["-m", "pytest", "-q", "-rA", "--tb=short", test.file])
            from autodebug.localize import parse_frames

            output = res.stdout + res.stderr
            ok, reason = classify_repro_v2(output, res.returncode, parse_frames(output))
            if ok:
                self.repro_file, self.repro_code = test.file, test.code
            self.events.append(f"reproduce: {reason}")
            return ReproResult(ok=ok, detail=reason)

        return self._timed("reproduce", run)

    def localize(self, state: GraphState) -> list[GCandidate]:
        def run() -> list[GCandidate]:
            assert self.idx is not None and self.repro_file is not None
            tests = [self.repro_file, *self._existing_tests()]
            with LocalSandbox(self.repo, python=self.python, timeout_s=self.timeout) as sbx:
                sbx.write(self.repro_file, self.repro_code or "")
                # coverage 7.x : le contexte dynamique se règle par fichier de configuration.
                sbx.write("cov.ini", "[run]\ndynamic_context = test_function\n")
                cov = sbx.run(
                    [
                        "-m",
                        "coverage",
                        "run",
                        "--rcfile=cov.ini",
                        "-m",
                        "pytest",
                        "-q",
                        "-rA",
                        "--tb=short",
                        *tests,
                    ]
                )
                json_run = sbx.run(
                    [
                        "-m",
                        "coverage",
                        "json",
                        "--rcfile=cov.ini",
                        "--show-contexts",
                        "-o",
                        "cov.json",
                    ]
                )
                coverage = load_coverage(sbx.read("cov.json")) if json_run.ok else None
            failed, passed = parse_test_results(cov.stdout)
            self.last_frames = parse_frames(cov.stdout)
            ranked = fuse_candidates(
                self.idx, state["issue_text"], self.last_frames, coverage, failed, passed
            )
            self.ranked = ranked
            self.events.append(
                f"localize: échoués={failed} réussis={len(passed)} cadres={len(self.last_frames)}"
            )
            out: list[GCandidate] = []
            for item in ranked:
                sym = self.idx.symbols[item.symbol]
                out.append(
                    GCandidate(file=sym.file, symbol=sym.id.split("::", 1)[-1], score=item.score)
                )
            return out

        return self._timed("localize", run)

    def explain(self, state: GraphState) -> dict[str, Any] | None:
        def run() -> dict[str, Any] | None:
            assert self.idx is not None
            lines = []
            for item in self.ranked:
                sym = self.idx.symbols[item.symbol]
                lines.append(
                    f"## {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:1200]}"
                )
            try:
                cause = self.llm.generate(
                    "explain",
                    RootCause,
                    {
                        "issue": state["issue_text"],
                        "repro_test": self.repro_code or "",
                        "candidates": "\n\n".join(lines),
                    },
                )
            except LLMError as exc:
                self.events.append(f"explain: échec LLM ({exc})")
                return None
            self.events.append(f"explain: {cause.symbol} ({cause.file}:{cause.line})")
            return cause.model_dump()

        return self._timed("explain", run)

    def generate_patches(self, state: GraphState) -> list[Patch]:
        def run() -> list[Patch]:
            cause = state.get("root_cause") or {}
            target = self.repo / str(cause.get("file", ""))
            source = _excerpt(target, limit=400) if target.is_file() else ""
            try:
                cands = generate_candidates(
                    self.llm,
                    {
                        "issue": state["issue_text"],
                        "root_cause": json.dumps(cause, ensure_ascii=False),
                        "source": source,
                    },
                )
            except LLMError as exc:
                self.events.append(f"generate_patches: échec LLM ({exc})")
                return []
            rnd = state.get("patch_rounds", 1)
            return [
                Patch(
                    name=f"{c.name}-t{rnd}",
                    edits=tuple((e.file, e.search, e.replace) for e in c.edits),
                )
                for c in cands
            ]

        return self._timed("generate_patches", run)

    def validate(self, state: GraphState, patches: list[Patch]) -> list[Validation]:
        def run() -> list[Validation]:
            from autodebug.repair import Candidate as RCandidate
            from autodebug.sandbox import Edit

            results: list[Validation] = []
            for p in patches:
                cand = RCandidate(p.name, tuple(Edit(f, s, r) for f, s, r in p.edits))
                v = validate_patch(
                    self.repo,
                    cand,
                    self.repro_file or "tests/test_repro.py",
                    self.repro_code or "",
                    self._existing_tests(),
                    timeout_s=self.timeout,
                    sandbox_factory=functools.partial(LocalSandbox, python=self.python),
                )
                results.append(
                    Validation(
                        patch=p.name,
                        passes_repro=v.passes_repro,
                        passes_regression=v.passes_regression,
                    )
                )
            return results

        return self._timed("validate", run)


STATUT_NON_VERIFIE = "NON VÉRIFIÉ par reproduction"


def statut_patch(selected: str | None, repro_valide: bool) -> str:
    """Statut explicite du patch retenu. Sans reproduction valide, jamais « vérifié »."""
    if not selected:
        return "aucun patch"
    return "vérifié par reproduction" if repro_valide else STATUT_NON_VERIFIE


def run_case(
    case_dir: Path,
    llm: LLMClient | ReplayClient,
    *,
    repo: Path | None = None,
    issue_file: Path | None = None,
    python: str | None = None,
) -> tuple[dict[str, Any], RealSteps]:
    """Lance le graphe. Par défaut : case_dir/repo et case_dir/issue.txt (cas toybugs)."""
    repo = repo or Path(case_dir) / "repo"
    issue = (issue_file or Path(case_dir) / "issue.txt").read_text(encoding="utf-8")
    steps = RealSteps(repo, llm, python=python)
    graph = build_graph(steps)
    final = graph.invoke({"issue_text": issue, "repo_path": str(repo)}, {"recursion_limit": 80})
    final["candidates"] = [asdict(c) for c in final.get("candidates", [])]
    final["validations"] = [asdict(v) for v in final.get("validations", [])]
    final["patches"] = [
        {"name": p.name, "edits": [list(e) for e in p.edits]} for p in final.get("patches", [])
    ]
    final["statut_patch"] = statut_patch(final.get("selected"), bool(final.get("repro_ok")))
    return final, steps


def render_markdown(case_name: str, final: dict[str, Any], steps: RealSteps) -> str:
    lines = [f"# Rapport — {case_name}", "", f"**Statut** : {final.get('status')}", ""]
    if final.get("selected"):
        lines += [f"**Patch retenu** : {final.get('selected')} — {final.get('statut_patch')}", ""]
    lines += ["## Journal du graphe", *[f"- {entry}" for entry in final.get("log", [])], ""]
    lines += [
        "## Candidats de localisation",
    ]
    for c in final.get("candidates", []):
        lines.append(f"- {c['file']} :: {c['symbol']} (score {c['score']:.4f})")
    cause = final.get("root_cause")
    lines += ["", "## Cause racine", ""]
    lines.append(f"{cause['cause']}" if cause else "non déterminée")
    if cause:
        lines.append(f"- emplacement : {cause['file']}:{cause['line']} ({cause['symbol']})")
    lines += ["", "## Temps par étape (réels)", ""]
    for step, sec in steps.timings.per_step.items():
        lines.append(f"- {step} : {sec:.1f} s ({steps.timings.calls.get(step, 0)} appel(s))")
    return "\n".join(lines) + "\n"
