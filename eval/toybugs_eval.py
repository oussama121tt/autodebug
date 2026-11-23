"""K5 : évaluation du pipeline sur les 3 dépôts jouets, selon tests/fixtures/toybugs/CRITERES.md.

- Le pipeline ne voit que repo/ et issue.txt. oracle/reference.patch n'est utilisé QUE par ce
  harnais, pour vérifier la reproduction (le test doit passer après le patch de référence).
- Critères écrits à l'avance (CRITERES.md) : reproduction, rang de la bonne fonction, explication.
- Progression : « n/3 » et temps restant estimé d'après la durée moyenne réelle par cas.

Usage : uv run python -m eval.toybugs_eval
"""

from __future__ import annotations

import ast
import json
import re as _re
import subprocess
import sys
import time
from pathlib import Path

from autodebug.config import DATA_DIR
from autodebug.llm import LLMClient, LLMConfig
from autodebug.localize import parse_frames
from autodebug.pipeline import (
    STATUT_NON_VERIFIE,
    classify_repro_v2,
    render_markdown,
    run_case,
    statut_patch,
)
from autodebug.sandbox import Edit, LocalSandbox

ROOT = Path(__file__).resolve().parents[1]
TOYBUGS = ROOT / "tests" / "fixtures" / "toybugs"
RESULTS = ROOT / "eval" / "results" / "toybugs_eval.json"

# Critères v2 (CRITERES.md, section v2) : mots-clés en mots entiers, d'au moins 4 caractères.
CASES: dict[str, dict] = {
    "bug_pagination": {
        "symbol": "paginate",
        "file": "pkg/pagination.py",
        "mecanisme": ["décalage", "off-by-one", "borne", "exclusif"],
        "element": ["slice", "tranche", "page_size", "items"],
    },
    "bug_none_name": {
        "symbol": "normalize_name",
        "file": "pkg/users.py",
        "mecanisme": ["None", "absent", "manquant"],
        "element": ["name", "strip"],
    },
    "bug_units_kib": {
        "symbol": "to_bytes",
        "file": "pkg/sizes.py",
        "mecanisme": ["1000", "1024", "kibi", "unité", "conversion"],
        "element": ["octets", "bytes", "1024", "kibi"],
    },
}


# v1 (K5, conservée pour traçabilité) : sous-chaînes, dont des mots trop courts (fin, end, -1).
CASES_V1_KEYWORDS = {
    "bug_pagination": {
        "mecanisme": ["décalage", "off-by-one", "borne", "fin", "exclusif", "-1"],
        "element": ["end", "slice", "tranche", "page_size", "items["],
    },
    "bug_none_name": {
        "mecanisme": ["None", "absent", "manquant", "get"],
        "element": ["name", "strip", ".get("],
    },
    "bug_units_kib": {
        "mecanisme": ["1000", "1024", "kibi", "unité", "conversion"],
        "element": ["KIB", "octets", "bytes", "1024"],
    },
}
# v2 (L0) : mots entiers (\b), mots-clés d'au moins 4 caractères.
KEYWORD_MIN_LEN = 4


def keyword_hits(text: str, keywords: list[str]) -> list[str]:
    """Mots-clés présents en mots entiers (sans casse), d'au moins KEYWORD_MIN_LEN caractères."""
    hits = []
    for kw in keywords:
        if len(kw) < KEYWORD_MIN_LEN:
            continue
        if _re.search(r"\b" + _re.escape(kw) + r"\b", text, _re.IGNORECASE):
            hits.append(kw)
    return hits


def issue_path(case_dir: Path) -> Path:
    """issue.md (nouveau contrat) ou issue.txt (3 anciens jouets)."""
    md = case_dir / "issue.md"
    return md if md.is_file() else case_dir / "issue.txt"


def patch_path(case_dir: Path) -> Path:
    """oracle/patch.diff (nouveau contrat) ou oracle/reference.patch (3 anciens jouets)."""
    new = case_dir / "oracle" / "patch.diff"
    return new if new.is_file() else case_dir / "oracle" / "reference.patch"


def hidden_test_path(case_dir: Path) -> Path | None:
    p = case_dir / "oracle" / "test_hidden.py"
    return p if p.is_file() else None


def meta_of(case_dir: Path) -> dict:
    """meta.json ({famille, difficulte, titre}) ; absent pour les 3 anciens jouets."""
    p = case_dir / "meta.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except ValueError:
        return {}


def case_dirs(only: set[str] | None = None) -> list[Path]:
    found = [
        p
        for p in sorted(TOYBUGS.iterdir())
        if p.is_dir()
        and (p / "repo").is_dir()
        and issue_path(p).is_file()
        and patch_path(p).is_file()
        and (not only or p.name in only)
    ]
    return found


def _enclosing_function(source: str, line: int) -> str | None:
    """Nom de la fonction ou méthode la plus interne qui contient ``line`` (1-indexée)."""
    best: tuple[int, str] | None = None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            end = node.end_lineno or node.lineno
            if node.lineno <= line <= end and (best is None or end - node.lineno < best[0]):
                best = (end - node.lineno, node.name)
    return best[1] if best else None


def derive_spec(case_dir: Path) -> dict | None:
    """Cible de la localisation, déduite du patch de référence (le banc seul le lit).

    Premier fichier .py modifié et fonction qui contient la première ligne modifiée. Critère
    d'explication des nouveaux jouets : symbole et fichier corrects (pas de mots-clés écrits à
    l'avance, contrairement aux 3 anciens cas de CRITERES.md).
    """
    file = None
    old_line = 0
    for raw in patch_path(case_dir).read_text(encoding="utf-8").splitlines():
        if raw.startswith("+++ "):
            name = raw[4:].strip()
            name = name[2:] if name.startswith("b/") else name
            file = name if name.endswith(".py") and "/tests/" not in f"/{name}" else None
            continue
        m = _re.match(r"@@ -(\d+)(?:,\d+)? \+\d+", raw)
        if m:
            old_line = int(m.group(1))
            continue
        if file and old_line and raw[:1] in {"-", "+"} and not raw.startswith(("---", "+++")):
            src = case_dir / "repo" / file
            if not src.is_file():
                return None
            symbol = _enclosing_function(src.read_text(encoding="utf-8"), old_line)
            return {"symbol": symbol, "file": file, "mecanisme": [], "element": []}
        if file and old_line and raw[:1] in {" ", "-"}:
            old_line += 1
    return None


def spec_for(case_dir: Path) -> dict | None:
    return CASES.get(case_dir.name) or derive_spec(case_dir)


def hidden_test_result(case_dir: Path, final: dict) -> dict:
    """« Corrige vraiment » : le test caché passe après le patch retenu (sinon non mesuré)."""
    hidden = hidden_test_path(case_dir)
    if hidden is None:
        return {"mesure": False, "raison": "pas de test caché pour ce cas"}
    chosen = next((p for p in final.get("patches", []) if p["name"] == final.get("selected")), None)
    if chosen is None:
        return {"mesure": True, "corrige_vraiment": False, "raison": "aucun patch retenu"}
    with LocalSandbox(case_dir / "repo", timeout_s=180) as sbx:
        try:
            sbx.apply([Edit(f, se, rp) for f, se, rp in chosen["edits"]])
        except Exception as exc:  # patch non applicable : déjà vu par la validation
            return {
                "mesure": True,
                "corrige_vraiment": False,
                "raison": f"patch inapplicable : {exc}",
            }
        sbx.write("tests/test_hidden_oracle.py", hidden.read_text(encoding="utf-8"))
        res = sbx.run(["-m", "pytest", "-q", "tests/test_hidden_oracle.py"])
    return {"mesure": True, "corrige_vraiment": res.ok, "sortie": (res.stdout + res.stderr)[-600:]}


def verify_toybugs(only: set[str] | None = None) -> int:
    """Vérificateur sans LLM : tests existants verts, test caché rouge puis vert (référence)."""
    bad = 0
    for case in case_dirs(only):
        hidden = hidden_test_path(case)
        with LocalSandbox(case / "repo", timeout_s=180) as sbx:
            existing = sbx.run(["-m", "pytest", "-q", "tests"])
            steps = {"tests_existants_verts": existing.ok}
            if hidden is not None:
                sbx.write("tests/test_hidden_oracle.py", hidden.read_text(encoding="utf-8"))
                red = sbx.run(["-m", "pytest", "-q", "tests/test_hidden_oracle.py"])
                steps["test_cache_rouge_avant"] = not red.ok
                applied = subprocess.run(
                    ["git", "apply", str(patch_path(case))],
                    cwd=sbx.root,
                    capture_output=True,
                    text=True,
                )
                green = sbx.run(["-m", "pytest", "-q", "tests/test_hidden_oracle.py"])
                steps["reference_appliquee"] = applied.returncode == 0
                steps["test_cache_vert_apres"] = applied.returncode == 0 and green.ok
                regress = sbx.run(["-m", "pytest", "-q", "tests"])
                steps["tests_existants_verts_apres"] = regress.ok
            else:
                steps["test_cache"] = "absent (ancien jouet)"
        ok = all(v is True for k, v in steps.items() if k != "test_cache")
        bad += 0 if ok else 1
        print(f"{'OK ' if ok else 'NON'} {case.name}: {steps}", flush=True)
    print(f"{len(case_dirs(only)) - bad} / {len(case_dirs(only))} cas conformes", flush=True)
    return 1 if bad else 0


def _symbol_matches(candidate_symbol: str, expected: str) -> bool:
    return candidate_symbol == expected or candidate_symbol.endswith("." + expected)


def oracle_reproduction(case_dir: Path, repro_file: str | None, repro_code: str | None) -> dict:
    """Oracle : échec sur le code bogué (assertion), succès après le patch de référence."""
    if not repro_file or not repro_code:
        return {
            "reproduction_ok": False,
            "raison": "aucun test de reproduction validé par le pipeline",
        }
    repo = case_dir / "repo"
    patch = patch_path(case_dir)
    with LocalSandbox(repo, timeout_s=180) as sbx:
        sbx.write(repro_file, repro_code)
        buggy = sbx.run(["-m", "pytest", "-q", "-rA", "--tb=short", repro_file])
        out = buggy.stdout + buggy.stderr
        # Critère v2, le même que le pipeline (graph.reproduce), sinon banc et pipeline divergent.
        fails_ok, why = classify_repro_v2(out, buggy.returncode, parse_frames(out))
        applied = subprocess.run(
            ["git", "apply", str(patch)], cwd=sbx.root, capture_output=True, text=True
        )
        fixed = sbx.run(["-m", "pytest", "-q", repro_file])
    passes_after = applied.returncode == 0 and fixed.ok
    return {
        "reproduction_ok": bool(fails_ok and passes_after),
        "echoue_sur_bogue": fails_ok,
        "raison_bogue": why,
        "patch_de_reference_applique": applied.returncode == 0,
        "passe_apres_patch_reference": passes_after,
    }


def judge_explanation(spec: dict, cause: dict | None) -> dict:
    if not cause:
        return {"explication_correcte": False, "raison": "pas d'explication"}
    text = " ".join(
        [str(cause.get("cause", ""))] + [str(e.get("note", "")) for e in cause.get("evidence", [])]
    )
    symbol_ok = _symbol_matches(str(cause.get("symbol", "")), spec["symbol"])
    file_ok = str(cause.get("file", "")).replace("\\", "/") == spec["file"]
    mech = keyword_hits(text, spec["mecanisme"])
    elem = keyword_hits(text, spec["element"])
    if not spec["mecanisme"]:  # nouveaux jouets : pas de mots-clés écrits à l'avance
        correct = symbol_ok and file_ok
    else:
        correct = symbol_ok and file_ok and bool(mech) and bool(elem)
    return {
        "explication_correcte": correct,
        "symbole_correct": symbol_ok,
        "fichier_correct": file_ok,
        "mots_mecanisme": mech,
        "mots_element": elem,
    }


def rank_of(candidates: list[dict], expected: str) -> int | None:
    for pos, cand in enumerate(candidates, start=1):
        if _symbol_matches(cand["symbol"], expected):
            return pos
    return None


def rescore(src: Path, dst: Path) -> int:
    """Rejuge les explications d'un résultat existant avec les critères v2 (sans LLM ni relance)."""
    data = json.loads(src.read_text(encoding="utf-8"))
    for row in data["cas"]:
        row["explication"] = judge_explanation(CASES[row["cas"]], row["cause_renvoyee"])
        row["rejuge_v2_depuis"] = src.name
    data["resume"]["explication_correcte"] = sum(
        1 for r in data["cas"] if r["explication"]["explication_correcte"]
    )
    dst.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(data["resume"], indent=2, ensure_ascii=False), flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Évaluation des toybugs (critères v2).")
    ap.add_argument("--model", default="qwen3.5-2b", help="nom du modèle envoyé à llama-server")
    ap.add_argument("--tag", default="2b_cpu_v1", help="suffixe du fichier de résultats")
    ap.add_argument("--rescore", type=Path, help="rejuge un résultat existant avec les critères v2")
    ap.add_argument("--sans-f3", action="store_true", help="comportement d'avant F3 (mesure avant)")
    ap.add_argument("--cas", nargs="*", help="sous-ensemble de cas (noms de dossiers)")
    ap.add_argument("--verifier", action="store_true", help="vérifie les jouets, sans LLM")
    args = ap.parse_args(argv)
    only = set(args.cas) if args.cas else None
    if args.verifier:
        return verify_toybugs(only)
    out = ROOT / "eval" / "results" / f"toybugs_eval_{args.tag}.json"
    if args.rescore:
        return rescore(args.rescore, out)
    llm = LLMClient(
        LLMConfig(
            base_url="http://127.0.0.1:8080", model=args.model, max_tokens=1500, timeout_s=900
        ),
        log_path=DATA_DIR / "logs" / f"eval_toybugs_{args.tag}.jsonl",
    )
    if not llm.health():
        print("serveur llama-server absent sur 127.0.0.1:8080", flush=True)
        return 2
    cases = case_dirs(only)
    total = len(cases)
    durations: list[float] = []
    rows: list[dict] = []
    for n, case_dir in enumerate(cases, start=1):
        name = case_dir.name
        spec = spec_for(case_dir)
        if spec is None or not spec.get("symbol"):
            print(
                f"[{n}/{total}] {name} : cible introuvable dans le patch de référence", flush=True
            )
            continue
        t0 = time.perf_counter()
        final, steps = run_case(case_dir, llm, issue_file=issue_path(case_dir), f3=not args.sans_f3)
        dt = time.perf_counter() - t0
        durations.append(dt)
        oracle = oracle_reproduction(case_dir, steps.repro_file, steps.repro_code)
        # Statut du patch selon l'oracle v2 (le pipeline n'est pas la référence de vérification).
        final["statut_patch"] = statut_patch(
            final.get("selected"), bool(oracle.get("reproduction_ok"))
        )
        reports = DATA_DIR / "reports"
        reports.mkdir(parents=True, exist_ok=True)
        (reports / f"{name}.md").write_bytes(render_markdown(name, final, steps).encode("utf-8"))
        cands = final.get("candidates", [])
        meta = meta_of(case_dir)
        row = {
            "cas": name,
            "famille": meta.get("famille"),
            "difficulte": meta.get("difficulte"),
            "corrige_vraiment": hidden_test_result(case_dir, final),
            "statut_pipeline": final.get("status"),
            "reproduction": oracle,
            "rang_bonne_fonction": rank_of(cands, spec["symbol"]),
            "candidats_top5": [f"{c['file']}::{c['symbol']}" for c in cands[:5]],
            "explication": judge_explanation(spec, final.get("root_cause")),
            "cause_renvoyee": final.get("root_cause"),
            "patch_selectionne": final.get("selected"),
            "statut_patch": statut_patch(
                final.get("selected"), bool(oracle.get("reproduction_ok"))
            ),
            "validations": final.get("validations", []),
            "temps_par_etape_s": steps.timings.per_step,
            "appels_llm_par_etape": steps.timings.calls,
            "duree_cas_s": round(dt, 1),
            "journal_graphe": final.get("log", []),
        }
        rows.append(row)
        avg = sum(durations) / len(durations)
        remaining = (total - n) * avg
        print(
            f"[{n}/{total}] {name} : pipeline={row['statut_pipeline']} "
            f"repro={oracle.get('reproduction_ok')} rang={row['rang_bonne_fonction']} "
            f"expl={row['explication']['explication_correcte']} "
            f"vrai={row['corrige_vraiment'].get('corrige_vraiment', 'non mesuré')} ({dt:.0f} s) "
            f"— reste ~{remaining / 60:.1f} min",
            flush=True,
        )

    summary = {
        "cas": total,
        "reproduction_ok": sum(1 for r in rows if r["reproduction"].get("reproduction_ok")),
        "rang_1": sum(1 for r in rows if r["rang_bonne_fonction"] == 1),
        "rang_top5": sum(1 for r in rows if r["rang_bonne_fonction"] is not None),
        "explication_correcte": sum(1 for r in rows if r["explication"]["explication_correcte"]),
        "patch_selectionne": sum(1 for r in rows if r["patch_selectionne"]),
        "patch_verifie_par_reproduction": sum(
            1 for r in rows if r["statut_patch"] == "vérifié par reproduction"
        ),
        "patch_NON_VERIFIE_par_reproduction": sum(
            1 for r in rows if r["statut_patch"] == STATUT_NON_VERIFIE
        ),
        "corrige_vraiment": sum(
            1 for r in rows if r["corrige_vraiment"].get("corrige_vraiment") is True
        ),
        "corrige_vraiment_mesure_sur": sum(1 for r in rows if r["corrige_vraiment"].get("mesure")),
        "duree_totale_s": round(sum(durations), 1),
        "f3": not args.sans_f3,
    }
    groups: dict[str, dict] = {}
    for key in ("famille", "difficulte"):
        for row in rows:
            label = row.get(key)
            if not label:
                continue
            g = groups.setdefault(
                f"{key}={label}",
                {
                    "cas": 0,
                    "reproduction": 0,
                    "rang_top5": 0,
                    "explication": 0,
                    "verifie": 0,
                    "vrai": 0,
                },
            )
            g["cas"] += 1
            g["reproduction"] += bool(row["reproduction"].get("reproduction_ok"))
            g["rang_top5"] += row["rang_bonne_fonction"] is not None
            g["explication"] += bool(row["explication"]["explication_correcte"])
            g["verifie"] += row["statut_patch"] == "vérifié par reproduction"
            g["vrai"] += row["corrige_vraiment"].get("corrige_vraiment") is True
    summary["par_groupe"] = groups
    out.write_bytes(
        (json.dumps({"resume": summary, "cas": rows}, indent=2, ensure_ascii=False) + "\n").encode(
            "utf-8"
        )
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
