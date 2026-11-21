"""K5 : évaluation du pipeline sur les 3 dépôts jouets, selon tests/fixtures/toybugs/CRITERES.md.

- Le pipeline ne voit que repo/ et issue.txt. oracle/reference.patch n'est utilisé QUE par ce
  harnais, pour vérifier la reproduction (le test doit passer après le patch de référence).
- Critères écrits à l'avance (CRITERES.md) : reproduction, rang de la bonne fonction, explication.
- Progression : « n/3 » et temps restant estimé d'après la durée moyenne réelle par cas.

Usage : uv run python -m eval.toybugs_eval
"""

from __future__ import annotations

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
from autodebug.sandbox import LocalSandbox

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
    patch = case_dir / "oracle" / "reference.patch"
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
    args = ap.parse_args(argv)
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
    total = len(CASES)
    durations: list[float] = []
    rows: list[dict] = []
    for n, (name, spec) in enumerate(CASES.items(), start=1):
        t0 = time.perf_counter()
        case_dir = TOYBUGS / name
        final, steps = run_case(case_dir, llm)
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
        row = {
            "cas": name,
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
            f"expl={row['explication']['explication_correcte']} ({dt:.0f} s) "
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
        "duree_totale_s": round(sum(durations), 1),
    }
    out.write_bytes(
        (json.dumps({"resume": summary, "cas": rows}, indent=2, ensure_ascii=False) + "\n").encode(
            "utf-8"
        )
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
