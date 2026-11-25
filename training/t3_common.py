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
import textwrap
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autodebug.context import reproduction_context  # noqa: E402
from autodebug.indexer import RepoIndex  # noqa: E402
from autodebug.llm import load_prompt  # noqa: E402
from autodebug.pipeline import (  # noqa: E402
    SBFL_MAX_TEST_FILES,
    SBFL_TOP_FILES,
    public_api_violation,
)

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
        "synth60.txt",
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


def _default_branch(url: str, cwd: Path) -> str:
    sortie = _git(["ls-remote", "--symref", url, "HEAD"], cwd=cwd, output=True)
    m = re.search(r"^ref:\s+refs/heads/(\S+)\s+HEAD$", sortie, re.MULTILINE)
    return m.group(1) if m else "main"


def clone_at(repo: str, commit: str | None, dst: Path) -> None:
    """Clone léger d'un commit (ou de la branche par défaut), fichiers ``.py`` seulement.

    Les miroirs SWE-smith ne conservent qu'un instantané (`Initial commit`) : le hash court
    du nom du miroir désigne le commit amont, pas un commit du miroir. On y clone donc la
    branche par défaut. Pour SWE-rebench, le commit complet est réellement disponible.
    """
    rm_tree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://github.com/{repo}.git"
    dst.mkdir()
    _git(["init", "-q"], cwd=dst)
    _git(["remote", "add", "origin", url], cwd=dst)
    branche = None if commit else _default_branch(url, dst)
    ref = commit or branche
    fetch = [
        "-c",
        "protocol.version=2",
        "fetch",
        "--depth",
        "1",
        "--filter=blob:none",
        "--quiet",
        "origin",
        ref,
    ]
    try:
        _git(fetch, cwd=dst)
        checkout = "FETCH_HEAD" if commit else f"origin/{branche}"
    except subprocess.CalledProcessError:
        _git(["fetch", "--filter=blob:none", "--quiet", "origin"], cwd=dst)
        checkout = "FETCH_HEAD" if commit else f"origin/{branche}"
    _git(["sparse-checkout", "init", "--no-cone"], cwd=dst)
    (dst / ".git" / "info" / "sparse-checkout").write_text("*.py\n", encoding="utf-8", newline="\n")
    try:
        _git(["checkout", "-q", "-f", checkout], cwd=dst)
    except subprocess.CalledProcessError:
        _git(["sparse-checkout", "disable"], cwd=dst)
        _git(["checkout", "-q", "-f", checkout], cwd=dst)


def head_commit(repo_dir: Path) -> str:
    """Empreinte du commit réellement extrait (contrôle « version avec le bug »)."""
    return _git(["rev-parse", "HEAD"], cwd=repo_dir, output=True).strip()


# ---------- extraction AST des tests (fichiers pytest autonomes) ----------


def _source(noeud: ast.AST, text: str) -> str:
    return ast.get_source_segment(text, noeud) or ""


def _indent_source(noeud: ast.AST, text: str, spaces: int = 4) -> str:
    """`ast.get_source_segment` ne décale que la première ligne : on normalise l'indentation."""
    segment = textwrap.dedent(_source(noeud, text))
    return "\n".join(
        (" " * spaces + ligne) if ligne.strip() else ligne for ligne in segment.splitlines()
    )


def extract_test(
    text: str, test_name: str, *, max_lines: int = 60, rejects: Counter | None = None
) -> str | None:
    """Renvoie un fichier pytest autonome (imports complets + un seul test), ou None.

    La cible est une fonction ou une méthode de classe repérée dans l'AST, jamais par regex.
    Une méthode est réémise dans une classe `TestRepro` (avec son `setUp` court si besoin) pour
    que `self` reste défini ; les imports multi-lignes sont copiés en entier. Les motifs de rejet
    sont comptés dans ``rejects`` quand il est fourni.
    """

    def refuse(motif: str) -> None:
        if rejects is not None:
            rejects[motif] += 1

    try:
        arbre = ast.parse(text)
    except SyntaxError:
        refuse("source_syntaxe_invalide")
        return None

    cible: ast.AST | None = None
    classe: ast.ClassDef | None = None
    for noeud in arbre.body:
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)) and noeud.name == test_name:
            cible = noeud
            break
        if isinstance(noeud, ast.ClassDef):
            for enfant in noeud.body:
                if (
                    isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and enfant.name == test_name
                ):
                    cible = enfant
                    classe = noeud
                    break
            if cible is not None:
                break
    if cible is None:
        refuse("test_absent")
        return None

    entete: list[str] = []
    for noeud in arbre.body:
        if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            break
        if isinstance(noeud, (ast.Import, ast.ImportFrom)):
            segment = _source(noeud, text)
            if segment:
                entete.append(segment)
        elif isinstance(noeud, (ast.Assign, ast.AnnAssign)):
            cibles = noeud.targets if isinstance(noeud, ast.Assign) else [noeud.target]
            if all(isinstance(c, ast.Name) and c.id.isupper() for c in cibles):
                segment = _source(noeud, text)
                if segment:
                    entete.append(segment)
    if sum(len(ligne.splitlines()) for ligne in entete) > 20:
        refuse("entete_trop_long")
        return None

    if classe is None:
        parties = [*entete, _source(cible, text)]
    else:
        bases = ", ".join(
            base for base in (_source(b, text) for b in classe.bases) if base
        )
        lignee = f"class TestRepro({bases}):" if bases else "class TestRepro:"
        setup = next(
            (
                n
                for n in classe.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.name in {"setUp", "setup_method"}
            ),
            None,
        )
        parties = [*entete, lignee]
        if setup is not None:
            parties.append(_indent_source(setup, text))
        parties.append(_indent_source(cible, text))

    code = "\n".join(parties).strip() + "\n"
    n_lignes = len(code.splitlines())
    if not (5 <= n_lignes <= max_lines):
        refuse("test_hors_5_60_lignes")
        return None
    violation = public_api_violation(code)
    if violation:
        refuse(f"api_privee:{violation.split(':')[0]}")
        return None
    try:
        ast.parse(code)
    except SyntaxError:
        refuse("test_syntaxe_invalide")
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
    """Applique les hunks d'un unified diff à un seul fichier (sans toucher au disque).

    Un hunk incohérent (contexte qui ne colle pas, ligne absente) est rejeté par un
    retour ``None`` plutôt que par une exception : les extraits de tests proviennent
    de commits parfois différents de celui qui a été cloné.
    """
    cible = path.removeprefix("a/")
    sections = re.split(r"(?m)^diff --git ", diff)
    lignes_orig = original.splitlines()
    for section in sections[1:]:
        entetes = [ln for ln in section.splitlines() if ln.startswith("+++ ")]
        if not entetes:
            continue
        cible_diff = entetes[0][4:].strip().removeprefix("b/")
        if cible_diff != cible:
            continue
        lignes = section.splitlines()
        resultat: list[str] = []
        curseur = 0
        i = 0
        while i < len(lignes):
            m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", lignes[i])
            if not m:
                i += 1
                continue
            debut = max(0, int(m.group(1)) - 1)
            if debut < curseur or debut > len(lignes_orig):
                return None
            resultat.extend(lignes_orig[curseur:debut])
            curseur = debut
            i += 1
            while (
                i < len(lignes)
                and not lignes[i].startswith("@@")
                and not lignes[i].startswith("diff --git")
            ):
                ln = lignes[i]
                if ln.startswith(("\\", "---", "+++")) or not ln:
                    i += 1
                    continue
                if ln.startswith("+"):
                    resultat.append(ln[1:])
                elif ln.startswith(("-", " ")):
                    if curseur >= len(lignes_orig) or lignes_orig[curseur] != ln[1:]:
                        return None
                    if ln.startswith(" "):
                        resultat.append(ln[1:])
                    curseur += 1
                else:
                    return None
                i += 1
        resultat.extend(lignes_orig[curseur:])
        return "\n".join(resultat) + ("\n" if resultat else "")
    return None


# ---------- prompt fidèle à l'agent gelé ----------


def make_index(repo: Path) -> RepoIndex:
    """Index BM25 v4 de l'agent : symboles seuls, tests exclus du corpus."""
    idx = RepoIndex(repo, cache_dir=None, module_fallback=False, exclude_tests=True)
    idx.build()
    return idx


def _all_test_files(repo: Path) -> list[str]:
    """Reproduit exactement `Pipeline._test_files` de l'agent gelé."""
    trouvés: list[str] = []
    for path in repo.rglob("*.py"):
        rel = path.relative_to(repo).as_posix()
        if "/.git/" in f"/{rel}" or ".egg-info" in rel:
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            trouvés.append(rel)
    return sorted(trouvés)


def _tests_for_stem(tous: list[str], stem: str) -> list[str]:
    noms = {f"test_{stem}.py", f"{stem}_test.py"}
    return [t for t in tous if t.rsplit("/", 1)[-1] in noms]


def _tests_near_bm25(
    issue: str, repo: Path, idx: RepoIndex, interdits: set[str]
) -> list[str]:
    """Copie de `Pipeline._tests_near_bm25`, moins les tests de `FAIL_TO_PASS`."""
    fichiers: list[str] = []
    for sym, _ in idx.search(issue, k=200):
        if sym.file not in fichiers:
            fichiers.append(sym.file)
        if len(fichiers) >= SBFL_TOP_FILES:
            break
    tests: list[str] = []
    tous = _all_test_files(repo)
    for fichier in fichiers:
        for test in _tests_for_stem(tous, Path(fichier).stem):
            if test not in tests:
                tests.append(test)
    return [t for t in tests[:SBFL_MAX_TEST_FILES] if t not in interdits]


def _normalise(texte: str) -> str:
    """Normalisation demandée : suppression des commentaires puis des espaces."""
    return re.sub(r"\s+", "", re.sub(r"(?m)#.*$", "", texte))


def fuite_cible(prompt: str, code: str, nom: str, interdits: set[str]) -> str | None:
    """Détecte tout signe du test cible dans l'entrée, y compris normalisé."""
    propre = _normalise(prompt)
    if re.search(r"\b" + re.escape(nom) + r"\b", prompt):
        return "nom_cible"
    if _normalise(code) in propre:
        return "corps_cible"
    for interdit in interdits:
        if "/" not in interdit and re.search(r"\b" + re.escape(interdit) + r"\b", prompt):
            return "nom_fail_to_pass"
    return None


def build_prompt(
    issue: str,
    repo: Path,
    *,
    index: RepoIndex | None = None,
    interdits: set[str] | None = None,
    cible: tuple[str, str, str] | None = None,
) -> tuple[str, list[str], str | None]:
    """Prompt octet pour octet identique au nœud `reproduce` de l'agent gelé.

    Les seules différences possibles sont les tests existants retirés parce qu'ils figurent
    dans `FAIL_TO_PASS` (anti-fuite) ; `fuite_cible` vérifie l'absence du nom et du corps cibles.
    """
    idx = index if index is not None else make_index(repo)
    # L'agent utilise k=3 pour le contexte, puis k=200 pour les fichiers de tests SBFL.
    top = [sym for sym, _ in idx.search(issue, k=3)]
    base = "\n\n".join(
        f"# {sym.id} (lignes {sym.start_line}-{sym.end_line})\n{sym.code[:1200]}" for sym in top
    )
    tests = _tests_near_bm25(issue, repo, idx, interdits or set())
    context = reproduction_context(base, top, repo, tests)
    prompt = load_prompt(
        "reproduce", {"issue": issue.strip(), "context": context, "feedback": "(aucun)"}
    )
    fuite = None
    if cible is not None:
        fuite = fuite_cible(prompt, cible[2], cible[1], interdits or set())
    return prompt, tests, fuite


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
