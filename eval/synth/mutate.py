"""L2 : générateur de bugs synthétiques par mutation AST (inspiré de SWE-smith, version simple).

Principes (voir eval/synth/README.md) :
- une mutation par fonction, un seul site, dans un fichier non-test ;
- la mutation est une édition de TEXTE aux positions exactes de l'AST (pas de ast.unparse) :
  le patch de référence reste minimal ;
- un mutant est gardé si : (a) au moins 1 test échoue, (b) au plus 5 tests échouent,
  (c) la suite ne dépasse pas le délai ; l'issue peut être écrite sans nommer la fonction mutée ;
- les tests qui échouent (F->P) sont retirés de la copie visible et rangés dans oracle/ ;
- l'issue est générée SANS LLM, à partir de l'assertion du test caché.
"""

from __future__ import annotations

import ast
import difflib
import json
import random
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from autodebug.sandbox import LocalSandbox

OPERATORS = ["borne", "comparaison", "garde_none", "constante", "bool", "return_anticipe"]
COMPARE_INVERSE = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.LtE: ast.Gt,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}
OP_TEXT = {
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
}
BORNE_SHIFT = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
TEST_DIR_NAMES = {"tests", "test", "testing"}
MAX_FAILING = 5


@dataclass(frozen=True)
class Site:
    op: str
    file: str  # chemin relatif POSIX
    function: str  # nom qualifié de la fonction englobante
    lineno: int
    col: int
    end_col: int
    detail: str  # ex. "Lt->LtE", "1->2", "if->pass"
    # étendue de l'instruction englobante (lignes) : une ligne exécutée suffit à dire qu'elle l'est
    span_lo: int = 0
    span_hi: int = 0


def _is_test_file(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1]
    return (
        any(p in TEST_DIR_NAMES for p in parts[:-1])
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name in {"conftest.py", "setup.py"}
    )


def _enclosing_functions(tree: ast.AST) -> dict[int, str]:
    """id(node) -> nom qualifié de la fonction la plus interne qui le contient."""
    owner: dict[int, str] = {}

    def visit(node: ast.AST, qual: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{qual}.{child.name}" if qual else child.name
                visit(child, q)
                continue
            if isinstance(child, ast.ClassDef):
                visit(child, f"{qual}.{child.name}" if qual else child.name)
                continue
            if qual:
                owner[id(child)] = qual
            visit(child, qual)

    visit(tree, "")
    return owner


def _stmt_header_span(stmt: ast.stmt) -> tuple[int, int]:
    """Lignes de l'en-tête d'une instruction (le corps est une autre instruction)."""
    if isinstance(stmt, ast.If | ast.While):
        return stmt.lineno, stmt.test.end_lineno or stmt.lineno
    if isinstance(stmt, ast.For | ast.AsyncFor):
        return stmt.lineno, stmt.iter.end_lineno or stmt.lineno
    if isinstance(stmt, ast.With | ast.AsyncWith):
        return stmt.lineno, stmt.items[-1].context_expr.end_lineno or stmt.lineno
    if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Try):
        return stmt.lineno, stmt.lineno
    return stmt.lineno, stmt.end_lineno or stmt.lineno


def _innermost_span(tree: ast.AST) -> dict[int, tuple[int, int]]:
    """id(nœud) -> étendue de l'instruction la plus interne qui le contient."""
    owner: dict[int, tuple[int, int]] = {}
    for stmt in ast.walk(tree):  # BFS : les instructions internes écrasent les externes
        if not isinstance(stmt, ast.stmt):
            continue
        span = _stmt_header_span(stmt)
        for node in ast.walk(stmt):
            if not isinstance(node, ast.stmt):
                owner[id(node)] = span
    return owner


def enumerate_sites(rel: str, source: str) -> list[Site]:
    """Tous les sites mutables d'un fichier non-test, avec leur fonction englobante."""
    tree = ast.parse(source)
    owner = _enclosing_functions(tree)
    spans = _innermost_span(tree)
    sites: list[Site] = []
    # constantes déjà couvertes par « borne » (dans Compare/Slice) : exclues de « constante »
    protected = {
        id(n)
        for c in ast.walk(tree)
        if isinstance(c, (ast.Compare, ast.Slice))
        for n in ast.walk(c)
    }

    def add(op: str, node: ast.AST, detail: str, multiline: bool = False) -> None:
        func = owner.get(id(node))
        single_line = node.lineno == getattr(node, "end_lineno", node.lineno)
        if func is None or (not multiline and not single_line):
            return
        lo, hi = spans.get(id(node), (node.lineno, node.lineno))
        sites.append(
            Site(
                op,
                rel,
                func,
                node.lineno,
                node.col_offset,
                node.end_col_offset,
                detail,
                lo,
                hi,
            )
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            op = node.ops[0]
            if type(op) in COMPARE_INVERSE:
                add(
                    "comparaison",
                    node,
                    f"{OP_TEXT[type(op)]}->{OP_TEXT[COMPARE_INVERSE[type(op)]]}",
                )
            if type(op) in BORNE_SHIFT:
                add("borne", node, f"{OP_TEXT[type(op)]}->{OP_TEXT[BORNE_SHIFT[type(op)]]}")
            for comp in node.comparators:
                if isinstance(comp, ast.Constant) and type(comp.value) is int:
                    add("borne", comp, f"{comp.value}->{comp.value + 1}")
        if isinstance(node, ast.BoolOp):
            add("bool", node, "and<->or")
        if isinstance(node, ast.If) and not node.orelse:
            test_src = ast.get_source_segment(source, node.test) or ""
            if re.search(r"\bis (not )?None\b|\bnot\b|len\(", test_src):
                add("garde_none", node, "if->pass", multiline=True)
            if len(node.body) == 1 and isinstance(node.body[0], ast.Return):
                add("return_anticipe", node, "if->pass", multiline=True)
        if isinstance(node, ast.Constant) and type(node.value) is int and id(node) not in protected:
            add("constante", node, f"{node.value}->{node.value + 1}")
    return sites


def _in_compare_or_slice(tree: ast.AST, const: ast.Constant) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Compare, ast.Slice)) and any(n is const for n in ast.walk(node)):
            return True
    return False


def apply_site(source: str, site: Site) -> str:
    """Applique la mutation par édition de texte à la position exacte du site."""
    lines = source.splitlines(keepends=True)
    if site.op in ("garde_none", "return_anticipe"):
        tree = ast.parse(source)
        target = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.If) and n.lineno == site.lineno and n.col_offset == site.col
        )
        indent = lines[site.lineno - 1][: target.col_offset]
        block = lines[target.lineno - 1 : target.end_lineno]
        new_lines = [indent + "pass\n"]
        return (
            "".join(lines[: target.lineno - 1] + new_lines + lines[target.end_lineno :])
            if block
            else source
        )
    raw = lines[site.lineno - 1].encode("utf-8")
    if site.op == "constante" or (
        site.op == "borne" and "->" in site.detail and site.detail.split("->")[0].isdigit()
    ):
        _, new = site.detail.split("->")
        new_raw = raw[: site.col] + new.encode() + raw[site.end_col :]
    else:
        seg = raw[site.col : site.end_col].decode("utf-8")
        if site.op == "bool":
            new_seg = re.sub(r"\band\b", "@@", seg, count=1)
            new_seg = re.sub(r"\bor\b", "and", new_seg, count=1).replace("@@", "or")
        else:
            old_text, new_text = site.detail.split("->")
            new_seg = (
                seg.replace(f" {old_text} ", f" {new_text} ", 1)
                if f" {old_text} " in seg
                else seg.replace(old_text, new_text, 1)
            )
        new_raw = raw[: site.col] + new_seg.encode("utf-8") + raw[site.end_col :]
    lines[site.lineno - 1] = new_raw.decode("utf-8")
    return "".join(lines)


def unified(rel: str, before: str, after: str) -> str:
    diff = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{rel}",
        tofile=f"b/{rel}",
        n=3,
    )
    return "".join(diff)


# FAILED (test) et SUBFAILED(args=…) (sous-test, pytest-subtests : utilisé par more-itertools)
_FAILED = re.compile(
    r"^(?:FAILED|SUBFAILED\(.*?\)) (?P<path>[^:\s]+)::(?P<name>[^\s\[]+)", re.MULTILINE
)
_ASSERT = re.compile(r"^E\s+assert (?P<left>.+?) == (?P<right>.+)$", re.MULTILINE)
_WHERE = re.compile(
    r"^E\s+\+\s+where (?P<obs>.+?) = (?P<call>[A-Za-z_][\w.]*\(.*\))\s*$", re.MULTILINE
)


def failing_tests(output: str) -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []
    for m in _FAILED.finditer(output):
        item = (m.group("path"), m.group("name"))
        if item not in seen:
            seen.append(item)
    return seen


def issue_from_output(output: str, func_name: str, file_rel: str) -> str | None:
    """Issue sans LLM : observé vs attendu, appel public utilisé. None si non exploitable."""
    m = _ASSERT.search(output)
    w = _WHERE.search(output)
    if not m or not w:
        return None
    call = w.group("call")
    callee = re.match(r"([A-Za-z_][\w.]*)\(", call).group(1).split(".")[-1]
    text = (
        f"Appeler `{call}` renvoie `{w.group('obs')}` au lieu de `{m.group('right')}`.\n"
        f"Le résultat attendu est `{m.group('right')}`. Merci de corriger ce comportement."
    )
    if callee == func_name or re.search(rf"\b{re.escape(func_name)}\b", text):
        return None  # l'issue nommerait la fonction mutée : mutant rejeté
    if file_rel.split("/")[-1] in text or file_rel in text:
        return None
    return text


def remove_functions(source: str, names: set[str]) -> str:
    """Retire du source les fonctions de test dont le nom figure dans ``names`` (AST, lignes)."""
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    spans = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            start = min([node.lineno] + [d.lineno for d in node.decorator_list])
            spans.append((start, node.end_lineno))
    for start, end in sorted(spans, reverse=True):
        del lines[start - 1 : end]
    return "".join(lines)


@dataclass
class Mutant:
    case_id: str
    library: str
    commit: str
    operator: str
    file: str
    function: str
    lineno: int
    detail: str
    failing: list[dict[str, str]]
    issue: str
    buggy_patch: str
    reference_patch: str


def evaluate_site(
    repo: Path,
    library: str,
    commit: str,
    venv_python: Path,
    site: Site,
    original: str,
    timeout_s: float = 90.0,
) -> Mutant | None:
    """Teste un site. Garde le mutant si les critères (a), (b), (c) et l'issue sont satisfaits."""
    mutant, _reason = evaluate_site_reason(
        repo, library, commit, venv_python, site, original, timeout_s
    )
    return mutant


# Motifs de rejet (journalisés par le constructeur).
REJECT_NO_CHANGE = "mutation_vide"
REJECT_SYNTAX = "syntaxe"
REJECT_TIMEOUT = "timeout"
REJECT_NO_FAILURE = "aucun_echec"
REJECT_TOO_MANY = "plus_de_5_echecs"
REJECT_ISSUE = "issue_rejetee"
REJECT_TOOL = "erreur_outillage"  # pytest n'a pas exécuté de test : ce n'est PAS « aucun échec »


def classify_run(returncode: int | None, output: str) -> tuple[list[tuple[str, str]], str | None]:
    """(échecs, erreur). Code 0 ou 1 avec un résumé « N passed/failed » : tests réellement exécutés.

    Code 2 à 5 (interruption, erreur interne, usage, « no tests collected »), absence de résumé,
    ou code 1 sans échec lisible : erreur d'outillage, jamais un verdict « aucun échec ».
    """
    if returncode not in (0, 1) or "no tests ran" in output:
        return [], REJECT_TOOL
    if not re.search(r"\b\d+ (passed|failed|error)", output):
        return [], REJECT_TOOL
    failing = failing_tests(output)
    if returncode == 1 and not failing:
        return [], REJECT_TOOL
    return failing, None


def evaluate_site_reason(
    repo: Path,
    library: str,
    commit: str,
    venv_python: Path,
    site: Site,
    original: str,
    timeout_s: float = 90.0,
) -> tuple[Mutant | None, str]:
    """Comme evaluate_site, mais renvoie aussi le motif de rejet (ou « accepte »)."""
    mutated = apply_site(original, site)
    if mutated == original:
        return None, REJECT_NO_CHANGE
    try:
        ast.parse(mutated)
    except SyntaxError:
        return None, REJECT_SYNTAX
    with LocalSandbox(repo, python=str(venv_python), timeout_s=timeout_s) as sbx:
        sbx.write(site.file, mutated)
        res = sbx.run(
            ["-m", "pytest", "-q", "-rfE", "--tb=short", "-p", "no:cacheprovider"],
            timeout_s=timeout_s,
        )
    if res.timed_out:
        return None, REJECT_TIMEOUT
    output = res.stdout + res.stderr
    failing, err = classify_run(res.returncode, output)
    if err:
        return None, err
    if not failing:
        return None, REJECT_NO_FAILURE
    if len(failing) > MAX_FAILING:
        return None, REJECT_TOO_MANY
    issue = issue_from_output(output, site.function.split(".")[-1], site.file)
    if issue is None:
        return None, REJECT_ISSUE
    mutant = Mutant(
        case_id="",
        library=library,
        commit=commit,
        operator=site.op,
        file=site.file,
        function=site.function,
        lineno=site.lineno,
        detail=site.detail,
        failing=[{"fichier": p, "test": n} for p, n in failing],
        issue=issue,
        buggy_patch=unified(site.file, original, mutated),
        reference_patch=unified(site.file, mutated, original),
    )
    return mutant, "accepte"


def write_case(root: Path, mutant: Mutant, original_tests: dict[str, str], index: int) -> Path:
    """Écrit les artefacts d'un cas : issue, patchs, tests cachés, métadonnées (petits fichiers)."""
    case_id = f"{mutant.library}-{index:03d}"
    case = root / case_id
    (case / "oracle" / "hidden").mkdir(parents=True, exist_ok=True)
    mutant.case_id = case_id
    (case / "issue.txt").write_bytes((mutant.issue + "\n").encode("utf-8"))
    (case / "buggy.patch").write_bytes(mutant.buggy_patch.encode("utf-8"))
    (case / "oracle" / "reference.patch").write_bytes(mutant.reference_patch.encode("utf-8"))
    hidden_files = sorted({f["fichier"] for f in mutant.failing})
    for rel in hidden_files:
        (case / "oracle" / "hidden" / Path(rel).name).write_bytes(
            original_tests[rel].encode("utf-8")
        )
    (case / "meta.json").write_bytes(
        (
            json.dumps(
                {**asdict(mutant), "hidden_files": hidden_files}, indent=2, ensure_ascii=False
            )
            + "\n"
        ).encode("utf-8")
    )
    return case


def materialize(case: Path, clean_repo: Path, work: Path) -> Path:
    """Construit le dépôt visible : copie propre + mutation, tests cachés retirés."""
    meta = json.loads((case / "meta.json").read_text(encoding="utf-8"))
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(clean_repo, work, ignore=shutil.ignore_patterns(".git"))
    subprocess.run(
        ["git", "apply", str(case / "buggy.patch")], cwd=work, check=True, capture_output=True
    )
    for f in meta["failing"]:
        path = work / f["fichier"]
        names = {x["test"] for x in meta["failing"] if x["fichier"] == f["fichier"]}
        path.write_text(
            remove_functions(path.read_text(encoding="utf-8"), names),
            encoding="utf-8",
            newline="\n",
        )
    return work


def hidden_tests_for(case: Path) -> dict[str, str]:
    """Fichiers cachés (copie complète) à rejouer côté oracle : nom -> contenu."""
    return {
        p.name: p.read_text(encoding="utf-8") for p in (case / "oracle" / "hidden").glob("*.py")
    }


def sample_sites(
    repo: Path, rng: random.Random, keep: Callable[[Site], bool] | None = None
) -> list[tuple[str, str, Site]]:
    """(fichier, source, site) : un site par fonction, tiré au hasard (une mutation par fonction).

    `keep` filtre les sites AVANT le tirage (ex. sites couverts par un test) : un site écarté
    après le tirage ferait perdre la fonction entière.
    """
    out: list[tuple[str, str, Site]] = []
    for path in sorted(repo.rglob("*.py")):
        rel = path.relative_to(repo).as_posix()
        if _is_test_file(rel) or ".git" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        try:
            sites = enumerate_sites(rel, source)
        except SyntaxError:
            continue
        by_func: dict[str, list[Site]] = {}
        for s in sites:
            if keep is None or keep(s):
                by_func.setdefault(s.function, []).append(s)
        for items in by_func.values():
            out.append((rel, source, rng.choice(items)))
    rng.shuffle(out)
    return out
