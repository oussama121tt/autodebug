"""Utilitaires T3' — construction d'exemples de reproduction (lecture seule de l'agent).

Aucun fichier de ``src/autodebug``, ``prompts`` ou ``eval/sets`` n'est modifié. L'indexeur BM25 v4
et la fonction de contexte de reproduction sont importés tels quels depuis l'agent gelé.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autodebug.context import reproduction_context  # noqa: E402
from autodebug.indexer import RepoIndex  # noqa: E402
from autodebug.pipeline import public_api_violation  # noqa: E402

SETS_DIR = REPO_ROOT / "eval" / "sets"
FT_DIR = REPO_ROOT / "data" / "ft"
RAW_DIR = REPO_ROOT / "data" / "raw"
SMITH_RAW = RAW_DIR / "SWE-bench__SWE-smith-py" / "data"
REBENCH_RAW = RAW_DIR / "nebius__SWE-rebench" / "data"
TOKENIZER_DIR = RAW_DIR / "Qwen__Qwen3.5-2B-tokenizer"
PROMPT_TEMPLATE = (REPO_ROOT / "prompts" / "reproduce.md").read_text(encoding="utf-8")
CUTOFF = "2026-03-02"  # les tâches d'entraînement sont créées strictement avant cette date
MAX_PER_REPO = 40

_IID = re.compile(r"^([A-Za-z0-9_.-]+)__(.+)-(\d+)$")
_SMITH_SHA = re.compile(r"\.[0-9a-f]{7,40}$")
_TEST_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# ---------- exclusion par dépôt ----------


def instance_repo(instance_id: str) -> str | None:
    """``owner__repo-123`` -> ``owner/repo`` (les tirets du nom sont conservés)."""
    m = _IID.match(instance_id.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


def smith_upstream_repo(row: dict[str, Any]) -> str | None:
    """Miroir ``swesmith/owner__repo.<sha>`` -> dépôt amont ``owner/repo``."""
    name = str(row.get("repo") or "").split("/", 1)[-1]
    if "__" not in name:
        return None
    owner, rest = name.split("__", 1)
    rest = _SMITH_SHA.sub("", rest)
    return f"{owner}/{rest}" if owner and rest else None


def excluded_repos() -> tuple[set[str], dict[str, int]]:
    """Tous les dépôts des six ensembles figés + `dev_easy` + `mined_pairs`."""
    repos: set[str] = set()
    counts: dict[str, int] = {}
    for name in (
        "final.txt",
        "ablation.txt",
        "compare.txt",
        "tuning.txt",
        "dev_easy.txt",
        "loc200.txt",
    ):
        n = 0
        for line in (SETS_DIR / name).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            n += 1
            repo = instance_repo(line)
            if repo:
                repos.add(repo)
        counts[name] = n
    n = 0
    for line in (SETS_DIR / "mined_pairs.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        n += 1
        repo = json.loads(line).get("repo")
        if repo:
            repos.add(str(repo))
    counts["mined_pairs.jsonl"] = n
    return repos, counts


# ---------- git minimal et nettoyage ----------


def _creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _git(args: list[str], cwd: Path, *, output: bool = False) -> str:
    cmd = ["git", "-c", "core.longpaths=true", *args]
    res = subprocess.run(
        cmd,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
        creationflags=_creation_flags(),
    )
    return res.stdout if output else ""


def rm_tree(path: Path) -> None:
    def retry(func: Any, p: str, _exc: Any) -> None:
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onerror=retry)


def clone_at(repo: str, commit: str | None, dst: Path) -> None:
    """Clone léger d'un seul commit, puis matérialise uniquement les fichiers ``.py``."""
    rm_tree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://github.com/{repo}.git"
    dst.mkdir()
    ref = commit or "HEAD"
    _git(["init", "-q"], cwd=dst)
    _git(["remote", "add", "origin", url], cwd=dst)
    try:
        _git(
            [
                "-c",
                "protocol.version=2",
                "fetch",
                "--depth",
                "1",
                "--filter=blob:none",
                "--quiet",
                "origin",
                ref,
            ],
            cwd=dst,
        )
        checkout = ref
    except subprocess.CalledProcessError:
        _git(["fetch", "--filter=blob:none", "--quiet", "origin"], cwd=dst)
        if commit is None:
            ref = _git(
                ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=dst, output=True
            ).strip()
            checkout = f"origin/{ref}"
        else:
            checkout = commit
    _git(["sparse-checkout", "init", "--no-cone"], cwd=dst)
    (dst / ".git" / "info" / "sparse-checkout").write_text("*.py\n", encoding="utf-8", newline="\n")
    try:
        _git(["checkout", "-q", "-f", checkout], cwd=dst)
    except subprocess.CalledProcessError:
        _git(["sparse-checkout", "disable"], cwd=dst)
        _git(["checkout", "-q", "-f", checkout], cwd=dst)


# ---------- extraction tree-sitter ----------


def _parser() -> Any:
    import tree_sitter as ts
    import tree_sitter_python as tsp

    return ts.Parser(ts.Language(tsp.language()))


def extract_test(text: str, test_name: str, *, max_lines: int = 60) -> str | None:
    """Renvoie un fichier pytest autonome (imports de tête + fonction cible), ou None.

    La cible est repérée par tree-sitter (fonction ou méthode de classe), pas par regex.
    """
    root = _parser().parse(text.encode("utf-8")).root_node
    lines = text.splitlines()
    cible = None
    for node in root.named_children:
        if node.type != "function_definition":
            continue
        name_node = node.child_by_field_name("name")
        if name_node is not None and lines[name_node.start_point[0]].strip() == test_name:
            cible = node
            break
        if node.type == "class_definition":
            body = node.child_by_field_name("body")
            if body is None:
                continue
            for child in body.named_children:
                if child.type != "function_definition":
                    continue
                nm = child.child_by_field_name("name")
                if nm is not None and lines[nm.start_point[0]].strip() == test_name:
                    cible = child
                    break
            if cible is not None:
                break
    if cible is None:
        return None
    # En-tête : imports et constantes avant la première définition (au plus 20 lignes).
    premiere_def = next(
        (
            n.start_point[0]
            for n in root.named_children
            if n.type in {"function_definition", "class_definition"}
        ),
        len(lines),
    )
    header: list[str] = []
    for line in lines[: min(premiere_def, 20)]:
        stripped = line.strip()
        import_ligne = stripped.startswith(("import ", "from "))
        constante = re.match(r"^[A-Z][A-Z0-9_]*\s*=", stripped)
        if not stripped or stripped.startswith("#") or import_ligne or constante:
            header.append(line)
    # Évacuer les lignes de décoration de la classe mère incompatibles avec un fichier nu.
    debut = cible.start_point[0]
    fin = cible.end_point[0] + 1
    body = "\n".join(lines[debut:fin]).rstrip()
    code = "\n".join([*header, body]).strip() + "\n"
    n_lines = len(code.splitlines())
    if not (5 <= n_lines <= max_lines):
        return None
    if public_api_violation(code):
        return None
    try:
        ast.parse(code)
    except SyntaxError:
        return None
    return code


def test_ids(entries: list[str] | Any) -> list[tuple[str, str]]:
    """``['tests/test_a.py::test_x', ...]`` -> [(chemin, nom du test)]."""
    out: list[tuple[str, str]] = []
    for item in entries or []:
        parts = str(item).split("::")
        if len(parts) < 2 or not parts[0].endswith(".py"):
            continue
        name = parts[-1].split("[", 1)[0]
        if _TEST_NAME.match(name):
            out.append((parts[0], name))
    return out


def patched_file(original: str, diff: str, path: str) -> str | None:
    """Applique les hunks d'un unified diff à un seul fichier (sans toucher au disque)."""
    cible = path.removeprefix("a/")
    sections = re.split(r"(?m)^diff --git ", diff)
    lignes_orig = original.splitlines()
    for section in sections[1:]:
        entetes = [ln for ln in section.splitlines() if ln.startswith("+++ ")]
        if not entetes or entetes[0][4:].strip().removeprefix("b/") != cible:
            continue
        lignes = section.splitlines()
        i = 0
        resultat: list[str] = []
        curseur = 0
        while i < len(lignes):
            m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", lignes[i])
            if not m:
                i += 1
                continue
            debut = int(m.group(1)) - 1
            if debut < curseur or debut > len(lignes_orig):
                return None
            resultat.extend(lignes_orig[curseur:debut])
            curseur = debut
            i += 1
            while i < len(lignes) and not lignes[i].startswith("@@"):
                ln = lignes[i]
                if ln.startswith("---"):
                    break
                if ln.startswith("\\"):
                    i += 1
                    continue
                if ln.startswith("+"):
                    resultat.append(ln[1:])
                elif ln.startswith("-"):
                    if lignes_orig[curseur] != ln[1:]:
                        return None
                    curseur += 1
                elif ln.startswith(" "):
                    if lignes_orig[curseur] != ln[1:]:
                        return None
                    resultat.append(ln[1:])
                    curseur += 1
                else:
                    return None
                i += 1
        resultat.extend(lignes_orig[curseur:])
        return "\n".join(resultat) + "\n"
    return None


# ---------- prompt fidèle à l'agent ----------


def _stem_tests(repo: Path, stems: list[str], *, limit: int = 2) -> list[str]:
    found: list[str] = []
    names = {name for stem in stems for name in (f"test_{stem}.py", f"{stem}_test.py")}
    for path in sorted(repo.rglob("*.py")):
        rel = path.relative_to(repo).as_posix()
        if path.name not in names:
            continue
        if rel not in found:
            found.append(rel)
        if len(found) >= limit:
            break
    return found


def make_index(repo: Path) -> RepoIndex:
    """Index BM25 v4 de l'agent : symboles seuls, tests exclus du corpus."""
    idx = RepoIndex(repo, cache_dir=None, module_fallback=False, exclude_tests=True)
    idx.build()
    return idx


def build_prompt(
    issue: str, repo: Path, *, k: int = 5, index: RepoIndex | None = None
) -> tuple[str, list[str]]:
    """Prompt exact du nœud reproduce, avec contexte BM25 v4 (tests exclus du corpus)."""
    idx = index if index is not None else make_index(repo)
    top = [sym for sym, _ in idx.search(issue, k=k)]
    base = "\n\n".join(
        f"# {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:1200]}" for sym in top
    )
    tests = _stem_tests(repo, [Path(sym.file).stem for sym in top])
    context = reproduction_context(base, top, repo, tests)
    prompt = (
        PROMPT_TEMPLATE.replace("{feedback}", "(aucun)")
        .replace("{issue}", issue.strip())
        .replace("{context}", context)
    )
    return prompt, tests


def completion(file_path: str, code: str) -> str:
    """Sortie JSON attendue par le nœud reproduce (un seul objet, aucun commentaire)."""
    return json.dumps({"file": file_path, "code": code}, ensure_ascii=False, separators=(",", ":"))


# ---------- écriture / hash ----------


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def counts_summary(values: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items(), key=lambda kv: (-kv[1], kv[0])))
