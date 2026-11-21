"""Diagnostic du pilote synth60 (9B GPU) à partir des artefacts. Aucun appel LLM.

Pour chaque cas :
  a. le test de reproduction retenu passe-t-il sur le dépôt d'origine (non muté) ?
  b. la fonction mutée est-elle dans le top-5 de la localisation finale (rang) ?
  c. les patchs générés touchent-ils la fonction mutée ? sont-ils l'inverse de la mutation ?
  d. (lecture manuelle des issues, pas dans ce script)
Sortie : data/diag/diag_synth60.json (une entrée par cas).
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from autodebug.config import DATA_DIR

ROOT = Path(__file__).resolve().parents[2]
SET = ROOT / "eval" / "sets" / "synth60.txt"
RES = ROOT / "eval" / "results" / "l3_9b_gpu"
JOURNAL = RES / "llm_journal.jsonl"
CLEAN = DATA_DIR / "synth" / "repos" / "boltons"
WORK = DATA_DIR / "synth" / "work"
CASES = DATA_DIR / "synth" / "cases"
PY = DATA_DIR / "synth" / "venv-boltons" / "Scripts" / "python.exe"
OUT = DATA_DIR / "diag"
TMP = Path(tempfile.gettempdir()) / "diag_synth60"


def load_journal() -> list[dict]:
    lines = JOURNAL.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def assign_rows(rows: list[dict], issues: dict[str, str]) -> dict[str, list[dict]]:
    """Attribue chaque ligne du journal à un cas : par texte d'issue, sinon au cas courant."""
    by_case: dict[str, list[dict]] = {cid: [] for cid in issues}
    current = None
    for r in rows:
        text = str(r.get("prompt") or "") + str(r.get("messages") or "")
        matches = [cid for cid, issue in issues.items() if issue and issue in text]
        if matches:
            current = max(matches, key=lambda c: len(issues[c]))
        if current is not None:
            by_case[current].append(r)
    return by_case


def copy_repo(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    return dst


def run_test(repo: Path, rel_file: str) -> tuple[int, str]:
    res = subprocess.run(
        [str(PY), "-m", "pytest", "-q", "-p", "no:cacheprovider", rel_file],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    return res.returncode, (res.stdout + res.stderr)[-400:]


def function_span(source: str, qualname: str) -> tuple[int, int] | None:
    """Plage de lignes (début, fin) de la fonction qualifiée (ex. LRI.update)."""
    tree = ast.parse(source)
    parts = qualname.split(".")

    def walk(nodes, depth):
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and (
                node.name == parts[depth]
            ):
                if depth == len(parts) - 1:
                    return node.lineno, node.end_lineno
                found = walk(node.body, depth + 1)
                if found:
                    return found
        return None

    return walk(tree.body, 0)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def reference_lines(ref_patch: str) -> tuple[list[str], list[str]]:
    minus, plus = [], []
    for line in ref_patch.splitlines():
        if line.startswith("---") or line.startswith("+++"):
            continue
        if line.startswith("-"):
            minus.append(norm(line[1:]))
        elif line.startswith("+"):
            plus.append(norm(line[1:]))
    return [m for m in minus if m], [p for p in plus if p]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    ids = [x for x in SET.read_text(encoding="utf-8").split() if x]
    metas = {
        cid: json.loads((CASES / cid / "meta.json").read_text(encoding="utf-8")) for cid in ids
    }
    issues = {cid: metas[cid]["issue"].strip() for cid in ids}
    by_case = assign_rows(load_journal(), issues)
    results = []
    for cid in ids:
        meta = metas[cid]
        child = json.loads((RES / f"{cid}.json").read_text(encoding="utf-8"))
        rows = by_case[cid]
        entry: dict = {
            "cas": cid,
            "operateur": meta["operator"],
            "fonction": meta["function"],
            "fichier": meta["file"],
            "reproduit": child.get("reproduit"),
            "rang_pipeline": child.get("rang_pipeline"),
            "rang_bm25": child.get("rang_bm25"),
            "patch_selectionne": child.get("patch_selectionne"),
            "lignes_journal": len(rows),
            "appels": {},
        }
        for r in rows:
            entry["appels"][r["node"]] = entry["appels"].get(r["node"], 0) + 1
        repro_rows = [r for r in rows if r["node"] == "reproduce"]
        if repro_rows:
            test = json.loads(repro_rows[-1]["response"])
            rel = test["file"]
            # a. test sur dépôt d'origine et sur dépôt muté
            orig = copy_repo(CLEAN, TMP / f"orig-{cid}")
            (orig / rel).parent.mkdir(parents=True, exist_ok=True)
            (orig / rel).write_text(test["code"], encoding="utf-8", newline="\n")
            rc_orig, out_orig = run_test(orig, rel)
            mut = copy_repo(WORK / cid, TMP / f"mut-{cid}")
            (mut / rel).parent.mkdir(parents=True, exist_ok=True)
            (mut / rel).write_text(test["code"], encoding="utf-8", newline="\n")
            rc_mut, _ = run_test(mut, rel)
            entry["test_reproduction"] = {
                "fichier": rel,
                "rc_sur_origine": rc_orig,
                "passe_sur_origine": rc_orig == 0,
                "rc_sur_mute": rc_mut,
                "echoue_sur_mute": rc_mut != 0,
                "fin_sortie_origine": out_orig[-200:] if rc_orig != 0 else "",
            }
        else:
            entry["test_reproduction"] = None
        # c. patchs
        gen_rows = [r for r in rows if r["node"] == "generate_patches"]
        mutant_src = (WORK / cid / meta["file"]).read_text(encoding="utf-8")
        span = function_span(mutant_src, meta["function"])
        mut_lines, orig_lines = reference_lines(meta["reference_patch"])
        patches = []
        for r in gen_rows:
            try:
                edits = json.loads(r["response"]).get("edits", [])
            except (json.JSONDecodeError, AttributeError):
                patches.append({"erreur": "sortie non analysable"})
                continue
            for e in edits:
                search, replace = e.get("search", ""), e.get("replace", "")
                touche_fichier = e.get("file") == meta["file"]
                dans_fonction = False
                if touche_fichier and span:
                    pos = mutant_src.find(search)
                    if pos >= 0:
                        line = mutant_src[:pos].count("\n") + 1
                        dans_fonction = span[0] <= line <= span[1]
                inverse = any(m in norm(search) for m in mut_lines) and any(
                    o in norm(replace) for o in orig_lines
                )
                patches.append(
                    {
                        "fichier": e.get("file"),
                        "touche_fichier_mute": touche_fichier,
                        "touche_fonction_mutee": dans_fonction,
                        "inverse_de_la_mutation": inverse,
                        "search": search[:160],
                        "replace": replace[:160],
                    }
                )
        entry["patchs"] = patches
        entry["patch_touche_fonction"] = any(p.get("touche_fonction_mutee") for p in patches)
        entry["patch_inverse"] = any(
            p.get("inverse_de_la_mutation") and p.get("touche_fonction_mutee") for p in patches
        )
        results.append(entry)
        print(
            cid,
            "reproduit",
            entry["reproduit"],
            "rang",
            entry["rang_pipeline"],
            "test_orig_ok",
            (entry["test_reproduction"] or {}).get("passe_sur_origine"),
            "patch_fonction",
            entry["patch_touche_fonction"],
            flush=True,
        )
    payload = json.dumps(results, ensure_ascii=False, indent=1)
    (OUT / "diag_synth60.json").write_text(payload, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
