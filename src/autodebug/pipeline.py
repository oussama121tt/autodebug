"""Pipeline réel : implémentation de l'interface Steps (K2) avec LLM (K3), bac à sable (K4),
localisation (localize.py) et validation (K6). Mode --replay : même pipeline, réponses du journal.

Oracle de reproduction (rappel de CRITERES.md) : le test doit échouer avec une AssertionError,
et non sur ImportError / ModuleNotFoundError / SyntaxError / NameError / erreur de collecte.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from autodebug.context import (
    issue_static_ranking,
    patch_source,
    reproduction_context,
)
from autodebug.events import Emit, EventList, edit_diff, noop
from autodebug.graph import Candidate as GCandidate
from autodebug.graph import GraphState, Patch, ReproResult, Validation, build_graph
from autodebug.indexer import RepoIndex
from autodebug.llm import LLMClient, LLMError
from autodebug.localize import fuse_candidates, load_coverage, parse_frames, parse_test_results
from autodebug.repair import generate_candidates, validate_patch
from autodebug.sandbox import LocalSandbox
from autodebug.schemas import ReproJudge, ReproTest, RootCause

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
SBFL_TOP_FILES = 5  # conteneur : fichiers BM25 dont on prend les tests pour la SBFL
SBFL_MAX_TEST_FILES = 6
REPRO_TRIES = 3  # essais de reproduction (génération + contrôles), avec retour d'échec au LLM


def public_api_violation(code: str) -> str | None:
    """Contrainte d'API publique : le test n'importe ni n'accède à un nom privé (préfixe « _»).

    Renvoie la raison du rejet, ou None. Les dunders (__init__, __eq__...) sont autorisés.
    """
    import ast

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"syntaxe invalide ({exc.msg})"
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name.startswith("_") and not _is_dunder(alias.name):
                    return f"import d'un nom privé : {alias.name}"
            if node.module and any(
                p.startswith("_") and not _is_dunder(p) for p in node.module.split(".")
            ):
                return f"import depuis un module privé : {node.module}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if any(p.startswith("_") and not _is_dunder(p) for p in alias.name.split(".")):
                    return f"import d'un module privé : {alias.name}"
        elif (
            isinstance(node, ast.Attribute)
            and node.attr.startswith("_")
            and not _is_dunder(node.attr)
        ):
            return f"accès à un attribut privé : .{node.attr}"
    return None


def repro_feedback(reason: str, stdout: str, stderr: str) -> str:
    """Retour au LLM après un test refusé : lignes d'erreur d'abord, puis fin de stdout.

    La fin brute de la sortie est souvent noyée sous des avertissements (stderr) et ne contient
    pas le message utile (ex. « NameError: name 'common' is not defined »).
    """
    lines = (stdout or "").splitlines()
    errors = [
        ln.strip()
        for ln in lines
        if ln.lstrip().startswith("E ") or re.search(r"\b\w+(Error|Exception)\b:", ln)
    ]
    errors = list(dict.fromkeys(errors))[:15]
    text = f"Le test échoue pour une mauvaise raison ({reason})."
    if errors:
        text += "\nErreurs :\n" + "\n".join(errors)
    text += "\nSortie pytest (fin) :\n" + (stdout or stderr or "")[-700:]
    return text


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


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


F3_FEATURES = ("secours", "fenetres", "repro")


def parse_f3(spec: bool | str | tuple[str, ...] | frozenset[str]) -> frozenset[str]:
    """Fonctionnalités F3 actives : True / « toutes » = les trois, False / « aucune » = aucune."""
    if spec is True or spec == "toutes":
        return frozenset(F3_FEATURES)
    if spec is False or spec in ("aucune", "", None):
        return frozenset()
    names = spec.split(",") if isinstance(spec, str) else list(spec)
    unknown = [n for n in names if n not in F3_FEATURES]
    if unknown:
        raise ValueError(f"fonctionnalité F3 inconnue : {unknown} (attendu : {F3_FEATURES})")
    return frozenset(names)


class RealSteps:
    """Étapes réelles. État interne : index, test de reproduction retenu, dernière localisation."""

    def __init__(
        self,
        repo: Path,
        llm: LLMClient | ReplayClient,
        *,
        sandbox_timeout: float = 180.0,
        python: str | None = None,
        sandbox_factory: Callable[..., Any] | None = None,
        emitter: Emit | None = None,
        f3: bool | str | tuple[str, ...] = True,
        loc: str = "complete",
    ):
        # f3 : les trois corrections de l'agent, activables séparément (mesure avant / après) :
        #   "secours" (localisation si la reproduction échoue), "fenetres" (contexte du patch),
        #   "repro" (contexte de reproduction). True = les trois ; False = comportement d'avant F3 ;
        #   ou une liste séparée par des virgules.
        # loc : « complete » (BM25 + pile d'appels + SBFL, défaut) ou « bm25 » (ablation :
        # localisation BM25 seule, sans exécuter les tests ; seule l'ablation réduite l'utilise).
        if loc not in ("complete", "bm25"):
            raise ValueError(f"localisation inconnue : {loc!r} (attendu : complete ou bm25)")
        self.loc = loc
        self.features = parse_f3(f3)
        self.f3 = bool(self.features)
        if "secours" not in self.features:
            self.localize_fallback = None  # type: ignore[method-assign]  # le graphe l'ignore
        self.repo = Path(repo)
        # Émetteur d'événements (interface graphique) : sans lui, appels vides, aucun effet.
        self.emit: Emit = emitter or noop
        self.llm = llm
        self.timeout = sandbox_timeout
        self.python = python  # interpréteur des bacs à sable (venv du dépôt évalué)
        # Fabrique de bac à sable (ex. conteneur Podman) : fabrique(source, timeout_s=...).
        # Absente : bac à sable local (comportement d'origine).
        self.sandbox_factory = sandbox_factory
        self.repro_tries: list[dict[str, Any]] = []
        self.issue_text: str = ""
        self._sbfl_tests: list[str] | None = None
        self._all_tests: list[str] | None = None
        self.regression_tests: list[str] = []
        self.idx: RepoIndex | None = None
        self.repro_file: str | None = None
        self.repro_code: str | None = None
        self.last_frames: list[tuple[str, int]] = []
        self.timings = RunTimings()
        self.events: list[str] = EventList(self.emit)  # chaque ajout est aussi émis (« log »)
        self.ranked: list[Any] = []

    # ---- utilitaires ----

    def _existing_tests(self) -> list[str]:
        """Tests exécutés pour la SBFL (et repris par le régime R).

        Bac à sable local (cas jouets) : tous les ``tests/test_*.py``. Conteneur (vrais dépôts,
        suites souvent énormes et hors de ``tests/``) : les fichiers de tests associés aux
        ``SBFL_TOP_FILES`` premiers fichiers BM25 de l'issue, au plus ``SBFL_MAX_TEST_FILES``.
        """
        if self.sandbox_factory is not None and self.idx is not None and self.issue_text:
            if self._sbfl_tests is None:
                self._sbfl_tests = self._tests_near_bm25(self.issue_text)
            return [t for t in self._sbfl_tests if t != self.repro_file]
        tests = sorted(
            p.relative_to(self.repo).as_posix() for p in (self.repo / "tests").glob("test_*.py")
        )
        return [t for t in tests if t != self.repro_file]

    def _test_files(self) -> list[str]:
        """Fichiers de tests du dépôt (``test_*.py`` ou ``*_test.py``), chemins relatifs."""
        if self._all_tests is None:
            found = []
            for p in self.repo.rglob("*.py"):
                rel = p.relative_to(self.repo).as_posix()
                if "/.git/" in f"/{rel}" or ".egg-info" in rel:
                    continue
                if p.name.startswith("test_") or p.name.endswith("_test.py"):
                    found.append(rel)
            self._all_tests = sorted(found)
        return self._all_tests

    def _tests_for_stem(self, stem: str) -> list[str]:
        names = {f"test_{stem}.py", f"{stem}_test.py"}
        return [t for t in self._test_files() if t.rsplit("/", 1)[-1] in names]

    def _tests_near_bm25(self, issue: str) -> list[str]:
        assert self.idx is not None
        files: list[str] = []
        for sym, _ in self.idx.search(issue, k=200):
            if sym.file not in files:
                files.append(sym.file)
            if len(files) >= SBFL_TOP_FILES:
                break
        tests: list[str] = []
        for f in files:
            for t in self._tests_for_stem(Path(f).stem):
                if t not in tests:
                    tests.append(t)
        return tests[:SBFL_MAX_TEST_FILES]

    def _regression_tests(self, cand) -> list[str]:
        """Régime R : tests exécutés pour la SBFL + tests des fichiers modifiés."""
        tests = list(self._existing_tests())
        for edit in cand.edits:
            stem = Path(edit.file).stem
            rel = f"tests/test_{stem}.py"
            if rel not in tests and (self.repo / rel).is_file() and rel != self.repro_file:
                tests.append(rel)
            if self.sandbox_factory is not None:
                tests += [t for t in self._tests_for_stem(stem) if t != self.repro_file]
        return sorted(set(tests))

    def _validate_factory(self, source, timeout_s: float | None = None):
        t = timeout_s or self.timeout
        if self.sandbox_factory is not None:
            return self.sandbox_factory(self.repo, timeout_s=t)
        return LocalSandbox(source, python=self.python, timeout_s=t)

    def _timed(self, step: str, fn, *args, **kwargs):
        self.emit("step_start", step=step)
        started = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            elapsed = time.perf_counter() - started
            self.timings.add(step, elapsed)
            self.emit("step_end", step=step, seconds=round(elapsed, 3))

    def _context_for_llm(self, issue: str) -> str:
        assert self.idx is not None
        parts = []
        top = [sym for sym, _ in self.idx.search(issue, k=3)]
        for sym in top:
            parts.append(f"# {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:1200]}")
        base = "\n\n".join(parts)
        if "repro" not in self.features:
            return base
        # F3 (3) : chemin d'import réel + 1 ou 2 tests existants du module
        return reproduction_context(
            base, top, self.repo, [t for t in self._tests_near_bm25(issue) if t != self.repro_file]
        )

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

    def _sandbox(self, timeout_s: float | None = None):
        """Bac à sable sur le dépôt hôte (défaut) ou sur la fabrique fournie (conteneur)."""
        t = timeout_s or self.timeout
        if self.sandbox_factory is not None:
            return self.sandbox_factory(self.repo, timeout_s=t)
        return LocalSandbox(self.repo, python=self.python, timeout_s=t)

    def reproduce(self, state: GraphState) -> ReproResult:
        def run() -> ReproResult:
            from autodebug.localize import parse_frames

            self.issue_text = state["issue_text"]
            feedback = ""
            for attempt in range(1, REPRO_TRIES + 1):
                try:
                    test = self.llm.generate(
                        "reproduce",
                        ReproTest,
                        {
                            "issue": state["issue_text"],
                            "context": self._context_for_llm(state["issue_text"]),
                            "feedback": feedback or "(aucun)",
                        },
                    )
                except LLMError as exc:
                    self.events.append(f"reproduce essai {attempt}: échec LLM ({str(exc)[:120]})")
                    self.emit(
                        "repro_attempt", attempt=attempt, ok=False, rejet="llm", raison=str(exc)
                    )
                    feedback = "La sortie précédente n'était pas un JSON valide."
                    continue
                # 1. contrainte d'API publique (aucun import ni accès à un nom privé)
                static = public_api_violation(test.code)
                if static:
                    self.repro_tries.append(
                        {"essai": attempt, "rejet": "api_privee", "raison": static}
                    )
                    self.events.append(f"reproduce essai {attempt}: rejet ({static})")
                    self.emit(
                        "repro_attempt",
                        attempt=attempt,
                        ok=False,
                        rejet="api_privee",
                        raison=static,
                        file=test.file,
                        code=test.code,
                    )
                    feedback = f"Le test rejeté : {static}. Utilise uniquement l'API publique."
                    continue
                # 2. le test doit échouer pour une raison valide (critère v2)
                with self._sandbox() as sbx:
                    sbx.write(test.file, test.code)
                    res = sbx.run(["-m", "pytest", "-q", "-rA", "--tb=short", test.file])
                output = res.stdout + res.stderr
                ok, reason = classify_repro_v2(output, res.returncode, parse_frames(output))
                if not ok:
                    self.repro_tries.append(
                        {"essai": attempt, "rejet": "echec_non_valide", "raison": reason}
                    )
                    self.events.append(f"reproduce essai {attempt}: {reason}")
                    self.emit(
                        "repro_attempt",
                        attempt=attempt,
                        ok=False,
                        rejet="echec_non_valide",
                        raison=reason,
                        file=test.file,
                        code=test.code,
                        output=output[-8000:],
                    )
                    feedback = repro_feedback(reason, res.stdout, res.stderr)
                    continue
                # 3. juge : l'échec est-il cohérent avec l'issue ?
                verdict = self._judge_repro(state["issue_text"], test.code, output)
                if verdict is None or not verdict.coherent:
                    raison = verdict.raison if verdict else "juge indisponible"
                    self.repro_tries.append({"essai": attempt, "rejet": "juge", "raison": raison})
                    self.events.append(f"reproduce essai {attempt}: juge rejette ({raison[:120]})")
                    self.emit(
                        "repro_attempt",
                        attempt=attempt,
                        ok=False,
                        rejet="juge",
                        raison=raison,
                        file=test.file,
                        code=test.code,
                        output=output[-8000:],
                    )
                    feedback = f"L'échec ne correspond pas à l'issue : {raison}"
                    continue
                self.repro_file, self.repro_code = test.file, test.code
                self.repro_tries.append({"essai": attempt, "rejet": None, "raison": reason})
                self.events.append(f"reproduce essai {attempt}: ok ({reason})")
                self.emit(
                    "repro_attempt",
                    attempt=attempt,
                    ok=True,
                    rejet=None,
                    raison=reason,
                    juge=verdict.raison,
                    file=test.file,
                    code=test.code,
                    output=output[-8000:],
                )
                self.emit("repro_result", ok=True, detail=reason)
                return ReproResult(ok=True, detail=reason)
            detail = f"aucun test valide après {REPRO_TRIES} essais"
            self.emit("repro_result", ok=False, detail=detail)
            return ReproResult(ok=False, detail=detail)

        return self._timed("reproduce", run)

    def _judge_repro(self, issue: str, code: str, output: str) -> ReproJudge | None:
        try:
            return self.llm.generate(
                "judge_repro",
                ReproJudge,
                {"issue": issue, "test": code, "sortie": output[-1200:]},
            )
        except LLMError as exc:
            self.events.append(f"juge: échec LLM ({str(exc)[:120]})")
            return None

    def _localize_bm25(self, state: GraphState) -> list[GCandidate]:
        """Ablation : classement BM25 seul (ni pile d'appels, ni SBFL, aucun test exécuté)."""
        assert self.idx is not None
        self.last_frames = []
        self.ranked = fuse_candidates(self.idx, state["issue_text"], [], None, [], [])
        self.events.append("localize (ablation BM25 seul) : pile d'appels et SBFL désactivées")
        if self.emit is not noop:
            self.emit(
                "localize_result",
                candidates=self._signal_breakdown(state["issue_text"], None, [], []),
                failed=[],
                passed=0,
                sbfl=False,
                ablation="bm25",
            )
        return [
            GCandidate(
                file=self.idx.symbols[i.symbol].file,
                symbol=self.idx.symbols[i.symbol].id.split("::", 1)[-1],
                score=i.score,
            )
            for i in self.ranked
        ]

    def localize(self, state: GraphState) -> list[GCandidate]:
        def run() -> list[GCandidate]:
            assert self.idx is not None and self.repro_file is not None
            if self.loc == "bm25":
                return self._localize_bm25(state)
            tests = [self.repro_file, *self._existing_tests()]
            with self._sandbox() as sbx:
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
            if self.emit is not noop:
                self.emit(
                    "localize_result",
                    candidates=self._signal_breakdown(
                        state["issue_text"], coverage, failed, passed
                    ),
                    failed=failed,
                    passed=len(passed),
                    sbfl=coverage is not None,
                )
            out: list[GCandidate] = []
            for item in ranked:
                sym = self.idx.symbols[item.symbol]
                out.append(
                    GCandidate(file=sym.file, symbol=sym.id.split("::", 1)[-1], score=item.score)
                )
            return out

        return self._timed("localize", run)

    def localize_fallback(self, state: GraphState) -> list[GCandidate]:
        """F3 (1) : localisation quand la reproduction a échoué (pas de test, donc pas de SBFL).

        Fusion RRF de BM25 et d'un signal statique tiré de l'issue (pile d'appels collée dans
        l'issue, identifiants cités). Même format que ``localize`` ; aucune exécution de code.
        """
        from autodebug.localize import RRF_K, bm25_ranking, rrf_fuse

        def run() -> list[GCandidate]:
            assert self.idx is not None
            issue = state["issue_text"]
            rankings = {
                "bm25": bm25_ranking(self.idx, issue),
                "pile": issue_static_ranking(self.idx, issue),
                "sbfl": [],
            }
            self.ranked = rrf_fuse([rankings["bm25"], rankings["pile"]])[:5]
            out: list[GCandidate] = []
            detail: list[dict[str, Any]] = []
            for item in self.ranked:
                sym = self.idx.symbols[item.symbol]
                out.append(
                    GCandidate(file=sym.file, symbol=sym.id.split("::", 1)[-1], score=item.score)
                )
                signals = {}
                for name, ranking in rankings.items():
                    rank = ranking.index(item.symbol) + 1 if item.symbol in ranking else None
                    signals[name] = {
                        "rank": rank,
                        "contrib": round(1.0 / (RRF_K + rank), 6) if rank else 0.0,
                    }
                detail.append(
                    {
                        "file": sym.file,
                        "symbol": sym.id.split("::", 1)[-1],
                        "line": sym.start_line,
                        "end_line": sym.end_line,
                        "score": item.score,
                        "signals": signals,
                    }
                )
            self.events.append(f"localize (secours): {len(out)} candidats, reproduction échouée")
            self.emit(
                "localize_result",
                candidates=detail,
                failed=[],
                passed=0,
                sbfl=False,
                fallback=True,
            )
            return out

        return self._timed("localize", run)

    def _signal_breakdown(self, issue: str, coverage, failed, passed) -> list[dict[str, Any]]:
        """Pour l'affichage : rang et contribution RRF de chaque signal, par candidat retenu.

        Recalcule les trois classements avec les mêmes fonctions et les mêmes entrées que
        ``fuse_candidates`` : la somme des contributions est exactement le score fusionné.
        """
        from autodebug.localize import RRF_K, bm25_ranking, sbfl_ranking, stack_ranking

        assert self.idx is not None
        rankings = {
            "bm25": bm25_ranking(self.idx, issue),
            "pile": stack_ranking(self.idx, self.last_frames),
            "sbfl": sbfl_ranking(self.idx, coverage, failed, passed) if coverage else [],
        }
        out = []
        for item in self.ranked:
            sym = self.idx.symbols[item.symbol]
            signals = {}
            for name, ranking in rankings.items():
                rank = ranking.index(item.symbol) + 1 if item.symbol in ranking else None
                contrib = round(1.0 / (RRF_K + rank), 6) if rank else 0.0
                signals[name] = {"rank": rank, "contrib": contrib}
            out.append(
                {
                    "file": sym.file,
                    "symbol": sym.id.split("::", 1)[-1],
                    "line": sym.start_line,
                    "end_line": sym.end_line,
                    "score": item.score,
                    "signals": signals,
                }
            )
        return out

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
                self.emit("explain_result", cause=None, erreur=str(exc))
                return None
            self.events.append(f"explain: {cause.symbol} ({cause.file}:{cause.line})")
            self.emit("explain_result", cause=cause.model_dump())
            return cause.model_dump()

        return self._timed("explain", run)

    def _patch_source(self, target: Path, cause: dict[str, Any]) -> str:
        """Extraits du fichier fautif : fonction désignée + candidats du même fichier."""
        rel = str(cause.get("file", ""))
        text = target.read_text(encoding="utf-8", errors="replace")
        spans: list[tuple[int, int]] = []
        first_def = None
        if self.idx is not None:
            syms = [self.idx.symbols[i.symbol] for i in self.ranked if i.symbol in self.idx.symbols]
            spans += [(x.start_line, x.end_line) for x in syms if x.file == rel]
            line = cause.get("line")
            hit = self.idx.symbol_at(rel, int(line)) if isinstance(line, int) else None
            if hit is not None and hit.kind != "module":
                spans.insert(0, (hit.start_line, hit.end_line))
            defs = [
                self.idx.symbols[i].start_line
                for i in self.idx._by_file.get(rel, [])
                if self.idx.symbols[i].kind != "module"
            ]
            first_def = min(defs) if defs else None
        focus = cause.get("line") if isinstance(cause.get("line"), int) else None
        return patch_source(text, spans, focus, first_def)

    def generate_patches(self, state: GraphState) -> list[Patch]:
        def run() -> list[Patch]:
            cause = state.get("root_cause") or {}
            target = self.repo / str(cause.get("file", ""))
            if not target.is_file():
                source = ""
            elif "fenetres" not in self.features:
                source = _excerpt(target, limit=400)
            else:  # F3 (2) : fenêtres autour des fonctions localisées
                source = self._patch_source(target, cause)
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
                self.emit(
                    "patches", round=state.get("patch_rounds", 0) + 1, patches=[], erreur=str(exc)
                )
                return []
            rnd = state.get("patch_rounds", 1)
            patches = [
                Patch(
                    name=f"{c.name}-t{rnd}",
                    edits=tuple((e.file, e.search, e.replace) for e in c.edits),
                )
                for c in cands
            ]
            if self.emit is not noop:
                self.emit(
                    "patches",
                    round=rnd + 1,  # tour affiché à partir de 1 (le nom garde « -t<indice> »)
                    patches=[
                        {
                            "name": p.name,
                            "edits": [
                                {
                                    "file": f,
                                    "search": se,
                                    "replace": rp,
                                    "diff": edit_diff(self.repo, f, se, rp),
                                }
                                for f, se, rp in p.edits
                            ],
                        }
                        for p in patches
                    ],
                )
            return patches

        return self._timed("generate_patches", run)

    def validate(self, state: GraphState, patches: list[Patch]) -> list[Validation]:
        def run() -> list[Validation]:
            from autodebug.repair import Candidate as RCandidate
            from autodebug.sandbox import Edit

            results: list[Validation] = []
            for p in patches:
                cand = RCandidate(p.name, tuple(Edit(f, s, r) for f, s, r in p.edits))
                tests = self._regression_tests(cand)
                self.regression_tests = tests
                v = validate_patch(
                    self.repo,
                    cand,
                    self.repro_file or "tests/test_repro.py",
                    self.repro_code or "",
                    tests,
                    timeout_s=self.timeout,
                    sandbox_factory=self._validate_factory,
                )
                results.append(
                    Validation(
                        patch=p.name,
                        passes_repro=v.passes_repro,
                        passes_regression=v.passes_regression,
                    )
                )
                self.emit(
                    "validation",
                    name=p.name,
                    applied=v.applied,
                    passes_repro=v.passes_repro,
                    passes_regression=v.passes_regression,
                    detail=v.detail,
                    repro_output=v.repro_output,
                    tests=tests,
                )
            return results

        return self._timed("validate", run)


STATUT_NON_VERIFIE = "NON VÉRIFIÉ par reproduction"
# Règle de choix appliquée par le nœud « select » du graphe (graph.py), décrite pour l'affichage.
SELECT_RULE = (
    "premier patch, dans l'ordre de génération, qui passe à la fois le test de reproduction "
    "et les tests de non-régression"
)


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
    sandbox_factory: Callable[..., Any] | None = None,
    emitter: Emit | None = None,
    f3: bool | str | tuple[str, ...] = True,
    loc: str = "complete",
) -> tuple[dict[str, Any], RealSteps]:
    """Lance le graphe. Par défaut : case_dir/repo et case_dir/issue.txt (cas toybugs).

    ``sandbox_factory`` : bac à sable de reproduction, SBFL et validation (conteneur) ; sinon local.
    ``emitter`` : événements pour l'interface (``autodebug.events``) ; sans lui, aucun effet.
    """
    emit = emitter or noop
    repo = repo or Path(case_dir) / "repo"
    emit("step_start", step="ingest")
    if issue_file is None:  # issue.md (jouets v3) ou issue.txt (historiques)
        md = Path(case_dir) / "issue.md"
        issue_file = md if md.is_file() else Path(case_dir) / "issue.txt"
    issue = issue_file.read_text(encoding="utf-8")
    emit("step_end", step="ingest", seconds=0.0, chars=len(issue))
    steps = RealSteps(
        repo,
        llm,
        python=python,
        sandbox_factory=sandbox_factory,
        emitter=emitter,
        f3=f3,
        loc=loc,
    )
    graph = build_graph(steps)
    final = graph.invoke({"issue_text": issue, "repo_path": str(repo)}, {"recursion_limit": 80})
    final["candidates"] = [asdict(c) for c in final.get("candidates", [])]
    final["validations"] = [asdict(v) for v in final.get("validations", [])]
    final["patches"] = [
        {"name": p.name, "edits": [list(e) for e in p.edits]} for p in final.get("patches", [])
    ]
    final["statut_patch"] = statut_patch(final.get("selected"), bool(final.get("repro_ok")))
    if final["validations"]:  # l'étape de choix n'a de sens qu'après une validation
        emit(
            "select",
            selected=final.get("selected"),
            reason=SELECT_RULE
            if final.get("selected")
            else "aucun patch ne passe les deux contrôles",
            statut_patch=final["statut_patch"],
        )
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
