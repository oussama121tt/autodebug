"""L2 (sélection guidée) : on ne mute que des lignes exécutées par au moins un test.

- build_coverage_map : lance coverage.py (dynamic_context = test_function) une fois sur la suite
  propre de chaque dépôt, puis écrit {fichier: {ligne: [fichiers de test]}} dans data/synth/cov/.
- evaluate_guided : filtre rapide (seulement les fichiers de test qui couvrent la ligne), puis, si
  le filtre passe, le test complet avec les critères (a), (b), (c) inchangés.

Argument de correction du filtre : un test qui n'exécute jamais la ligne mutée ne peut pas échouer
à cause de la mutation. Donc les tests en échec sont inclus dans les tests qui couvrent la ligne :
- plus de 5 échecs dans le sous-ensemble => plus de 5 dans la suite complète (rejet) ;
- aucun échec dans le sous-ensemble : NON concluant (doctests et identifiants hors carte ne sont pas
  dans le sous-ensemble) : la suite complète tranche.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from eval.synth.mutate import (
    REJECT_TIMEOUT,
    REJECT_TOO_MANY,
    Mutant,
    Site,
    apply_site,
    classify_run,
    evaluate_site_reason,
)
from src.autodebug.sandbox import LocalSandbox

MAX_FAILING = 5
COV_DIR_NAME = "cov"


def _is_test_rel(rel: str) -> bool:
    name = rel.replace("\\", "/").rsplit("/", 1)[-1]
    return name.startswith("test_") or name.endswith("_test.py") or "/tests/" in "/" + rel


def _is_test_candidate(rel: str) -> bool:
    parts = rel.split("/")
    return any(x in ("test", "tests") for x in parts[:-1]) or parts[-1].startswith("test")


def _test_modules(clone: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Index des modules de test : nom pointé complet et nom court (basename, pour les étiquettes
    pytest sans paquet). Un __init__.py de dossier de test désigne le dossier (ex. tests/)."""
    full: dict[str, str] = {}
    base: dict[str, str] = {}
    for p in sorted(clone.rglob("*.py")):
        rel = p.relative_to(clone).as_posix()
        if (
            rel.startswith(".")
            or "/." in rel
            or "venv" in rel.split("/")
            or not _is_test_candidate(rel)
        ):
            continue
        target = rel
        stem = rel[:-3]
        if stem.endswith("/__init__"):
            stem = stem[: -len("/__init__")]
            target = stem + "/"
        dotted = stem.replace("/", ".")
        full.setdefault(dotted, target)
        base.setdefault(dotted.rsplit(".", 1)[-1], target)
    return full, base


def _resolve(label: str, modules: tuple[dict[str, str], dict[str, str]]) -> str | None:
    """Étiquette « pkg.module.Classe.fonction » -> identifiant pytest « fichier::Classe::fonction ».

    Un dossier de test (mixin dans __init__.py) ne donne qu'un dossier : le lien vers la sous-classe
    qui exécute le mixin n'est pas dans les contextes de couverture.
    """
    full, base = modules
    parts = label.split(".")
    for k in range(len(parts) - 1, 0, -1):
        mod = ".".join(parts[:k])
        target = full.get(mod) or (base.get(mod) if "." not in mod else None)
        if target is None:
            continue
        if target.endswith("/"):
            return target
        rest = parts[k:]
        return "::".join([target, *rest])
    return None


def build_coverage_map(clone: Path, venv_python: Path, out_json: Path, cov_dir: Path) -> dict:
    """Exécute la suite propre sous coverage (une fois), puis écrit la carte ligne -> tests."""
    cov_dir.mkdir(parents=True, exist_ok=True)
    rc = cov_dir / f"{clone.name}.ini"
    rc.write_text("[run]\ndynamic_context = test_function\n", encoding="utf-8", newline="\n")
    data_file = cov_dir / f"{clone.name}.coverage"
    if data_file.exists():
        data_file.unlink()
    env = {**os.environ, "COVERAGE_FILE": str(data_file)}
    subprocess.run(
        [
            str(venv_python),
            "-m",
            "coverage",
            "run",
            f"--rcfile={rc}",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        cwd=clone,
        env=env,
        capture_output=True,
        timeout=900,
        check=False,
    )
    return map_from_data(clone, data_file, out_json)


def map_from_data(clone: Path, data_file: Path, out_json: Path) -> dict:
    """Carte {fichier: {ligne: [fichiers de test]}} à partir d'un fichier de données coverage."""
    import coverage

    cov = coverage.Coverage(data_file=str(data_file), config_file=False)
    cov.load()
    data = cov.get_data()
    modules = _test_modules(clone)
    files: dict[str, dict[str, list[str]]] = {}
    unresolved = 0
    for measured in data.measured_files():
        p = Path(measured)
        try:
            rel = p.resolve().relative_to(clone.resolve()).as_posix()
        except ValueError:
            continue
        if _is_test_candidate(rel):
            continue
        per_line: dict[str, set[str]] = {}
        for lineno, labels in data.contexts_by_lineno(measured).items():
            for label in labels:
                if not label:
                    continue
                test_target = _resolve(label, modules)
                if test_target is None:
                    unresolved += 1
                    continue
                per_line.setdefault(str(lineno), set()).add(test_target)
                # identifiants pytest (fonctions) ; un dossier reste un dossier
        if per_line:
            files[rel] = {k: sorted(v) for k, v in per_line.items()}
    result = {"depot": clone.name, "fichiers": files, "etiquettes_non_resolues": unresolved}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )
    return result


def collect_index(clone: Path, venv_python: Path) -> dict[tuple[str, str], list[str]]:
    """Tests réellement collectés par pytest : (fichier, fonction) -> identifiants complets.

    Un mixin (ex. DecoratorTestMixin::test_x) n'est pas collecté ; ses tests le sont sous la
    sous-classe. Pytest seul connaît ce lien, d'où cette collecte.
    """
    res = subprocess.run(
        [
            str(venv_python),
            "-m",
            "pytest",
            "--co",
            "-q",
            "-o",
            "addopts=",
            "-p",
            "no:cacheprovider",
        ],
        cwd=clone,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    index: dict[tuple[str, str], list[str]] = {}
    for line in res.stdout.splitlines():
        node = line.strip()
        if "::" not in node:
            continue
        file = node.split("::")[0]
        func = node.split("::")[-1].split("[")[0]
        index.setdefault((file, func), []).append(node)
    return index


def refine_map(clone: Path, venv_python: Path, map_path: Path) -> dict:
    """Remplace chaque identifiant de mixin par les identifiants collectés de sa fonction.

    Un identifiant sans correspondance devient le fichier (exécution complète du fichier : plus
    large, mais toujours exacte comme filtre).
    """
    cmap = load_coverage_map(map_path)
    index = collect_index(clone, venv_python)
    unmatched = 0
    for per_line in cmap["fichiers"].values():
        for line, ids in per_line.items():
            new: set[str] = set()
            for ident in ids:
                if "::" not in ident:
                    new.add(ident)  # dossier ou fichier entier
                    continue
                file = ident.split("::")[0]
                func = ident.split("::")[-1].split("[")[0]
                found = index.get((file, func))
                if found:
                    new.update(found)
                else:
                    unmatched += 1
                    new.add(file)
            per_line[line] = sorted(new)
    cmap["identifiants_collectes"] = sum(len(v) for v in index.values())
    cmap["sans_correspondance"] = unmatched
    map_path.write_text(
        json.dumps(cmap, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )
    return cmap


def load_coverage_map(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def covering_tests(cmap: dict, site: Site) -> list[str] | None:
    """Identifiants de test qui exécutent l'instruction englobant le site ; None sinon.

    Test sur l'étendue de l'instruction, pas sur la seule ligne du nœud : pour une expression sur
    plusieurs lignes, coverage n'enregistre pas forcément la ligne du littéral muté.
    """
    per_line = cmap["fichiers"].get(site.file, {})
    lo = site.span_lo or site.lineno
    hi = site.span_hi or lo
    tests: set[str] = set()
    for line in range(lo, hi + 1):
        tests.update(per_line.get(str(line), []))
    return sorted(tests) or None


def evaluate_guided(
    repo: Path,
    library: str,
    commit: str,
    venv_python: Path,
    site: Site,
    original: str,
    cover_tests: list[str],
    timeout_s: float = 90.0,
) -> tuple[Mutant | None, str]:
    """Filtre rapide sur les seuls fichiers qui couvrent la ligne, puis évaluation complète."""
    mutated = apply_site(original, site)
    with LocalSandbox(repo, python=str(venv_python), timeout_s=timeout_s) as sbx:
        sbx.write(site.file, mutated)
        res = sbx.run(
            ["-m", "pytest", "-q", "-rfE", "--tb=short", "-p", "no:cacheprovider", *cover_tests],
            timeout_s=timeout_s,
        )
    if res.timed_out:
        return None, REJECT_TIMEOUT
    failing, err = classify_run(res.returncode, res.stdout + res.stderr)
    if err:
        return None, err
    if len(failing) > MAX_FAILING:
        return None, REJECT_TOO_MANY
    # aucun échec dans le sous-ensemble : pas de verdict sans la suite complète (doctests, etc.)
    return evaluate_site_reason(repo, library, commit, venv_python, site, original, timeout_s)
