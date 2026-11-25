"""Construit le kit A/B anonymisé pour l'évaluation des explications (mission E).

Entrées :
- rapports A1 (fiche ``a1.cause`` et candidats ``a1.candidats``) produits par l'agent évalué ;
- explications de la version de référence, produites plus tard par l'autre agent dans
  ``eval/results/baseline_explain/`` (même modèle, un seul appel, issue + top 5 des fonctions,
  sans preuves d'exécution) ;
- l'issue et le patch de référence via ``eval.swe_harness.load_task``.

Sorties : paires anonymisées HTML/JSONL, mapping A/B séparé, manifeste avec empreintes.
Le mapping n'est jamais inclus dans les pages d'annotation.

Usage typique :
    python eval/explain_eval/build_kit.py --set dev_easy \
        --baseline-dir data/explain_eval_test/baseline_explain \
        --out-dir data/explain_eval_test/output
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from eval.swe_harness import load_task  # noqa: E402

SETS = {
    "dev_easy": ROOT / "eval/sets/dev_easy.txt",
    "final": ROOT / "eval/sets/final.txt",
}
DEFAULT_REPORTS = {
    "dev_easy": ROOT / "eval/results/dev_easy_f3_secours+fenetres+repro",
    "final": ROOT / "eval/results/final",
}
DEFAULT_BASELINE = ROOT / "eval/results/baseline_explain"
HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "annoter.html"
GRILLE = HERE / "grille.md"
SOURCES = ("A1", "reference")
SOURCE_MARKERS = re.compile(
    r"\b(A1|A0|baseline|RootCause|llama-server|agent évalué|version de référence)\b",
    re.IGNORECASE,
)
CRITERES = ("cause", "emplacement", "preuves", "clarte")


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path: Path, obj: Any) -> None:
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def read_ids(set_name: str) -> list[str]:
    text = SETS[set_name].read_text(encoding="utf-8")
    ids = text.split()
    if len(ids) != len(set(ids)):
        raise ValueError(f"{set_name} : identifiants dupliqués")
    return ids


def unwrap(obj: dict[str, Any]) -> dict[str, Any]:
    for key in ("explanation", "root_cause", "cause_root", "resultat"):
        value = obj.get(key)
        if isinstance(value, dict):
            merged = dict(obj)
            merged.update(value)
            return unwrap(merged)
    return obj


def normalize_explanation(raw: Any, instance_id: str) -> dict[str, Any]:
    """Accepte un objet RootCause, un texte brut ou un JSON enveloppé."""
    if isinstance(raw, str):
        raw = {"cause": raw}
    if not isinstance(raw, dict):
        raise ValueError(f"{instance_id} : explication ni texte ni objet")
    obj = unwrap(raw)
    cause = str(
        obj.get("cause")
        or obj.get("explanation_text")
        or obj.get("explanation")
        or obj.get("texte")
        or ""
    ).strip()
    if not cause:
        raise ValueError(f"{instance_id} : explication sans cause")
    evidence: list[dict[str, Any]] = []
    for item in obj.get("evidence") or []:
        if isinstance(item, dict):
            evidence.append(
                {
                    "file": str(item.get("file") or "non fourni"),
                    "line": item.get("line"),
                    "note": str(item.get("note") or "").strip(),
                }
            )
        else:
            evidence.append({"file": "non fourni", "line": None, "note": str(item).strip()})
    return {
        "cause": cause,
        "file": str(obj.get("file") or "non fourni"),
        "symbol": str(obj.get("symbol") or "non fourni"),
        "line": obj.get("line"),
        "evidence": evidence,
    }


def render_explanation(explanation: dict[str, Any], instance_id: str) -> str:
    """Mise en forme identique pour les deux sources ; refuse tout marqueur de provenance."""
    parts = [
        explanation["cause"],
        "",
        f"Fichier : {explanation['file']}",
        f"Symbole : {explanation['symbol']}",
        f"Ligne : {explanation['line'] if explanation['line'] is not None else 'non fournie'}",
        "",
        "Preuves :",
    ]
    if explanation["evidence"]:
        for number, item in enumerate(explanation["evidence"], 1):
            line = item["line"]
            where = f"{item['file']}:{line}" if line is not None else item["file"]
            parts.append(f"{number}. {item['note']} ({where})")
    else:
        parts.append("Aucune preuve fournie.")
    text = "\n".join(parts)
    found = SOURCE_MARKERS.search(text)
    if found:
        raise ValueError(f"{instance_id} : marqueur de source « {found.group(0)} » dans une fiche")
    return text


def load_reports(reports_dir: Path, ids: list[str]) -> tuple[dict[str, dict], dict[str, str]]:
    reports: dict[str, dict] = {}
    skipped: dict[str, str] = {}
    wanted = set(ids)
    for path in sorted(reports_dir.glob("*.json")):
        instance_id = path.stem
        if instance_id not in wanted:
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            a1 = (report.get("a1") or {}).get("cause")
            if not a1:
                skipped[instance_id] = "rapport A1 sans fiche RootCause"
                continue
            candidates = (report.get("a1") or {}).get("candidats") or []
            if not candidates:
                candidates = (report.get("a1") or {}).get("bm25_top") or []
            reports[instance_id] = {
                "cause": a1,
                "candidats": [str(item) for item in candidates][:5],
                "fichier": str(path.relative_to(ROOT)),
            }
        except (OSError, ValueError) as exc:
            skipped[instance_id] = f"rapport illisible : {exc}"
    for instance_id in ids:
        if instance_id not in reports and instance_id not in skipped:
            skipped[instance_id] = "rapport A1 absent"
    return reports, skipped


def load_baselines(baseline_dir: Path, ids: list[str]) -> tuple[dict[str, Any], dict[str, str]]:
    baselines: dict[str, Any] = {}
    skipped: dict[str, str] = {}
    wanted = set(ids)
    if not baseline_dir.is_dir():
        return baselines, {iid: "dossier de référence absent" for iid in ids}
    for path in sorted(baseline_dir.iterdir()):
        records: list[tuple[str, Any]] = []
        if path.suffix == ".json":
            try:
                obj = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                skipped[path.stem] = f"JSON illisible : {exc}"
                continue
            records.append((str(obj.get("instance_id") or path.stem), obj))
        elif path.suffix == ".jsonl":
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError as exc:
                skipped[path.stem] = f"JSONL illisible : {exc}"
                continue
            for line in lines:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except ValueError as exc:
                    skipped[path.stem] = f"ligne JSONL illisible : {exc}"
                    continue
                records.append((str(obj.get("instance_id") or path.stem), obj))
        elif path.suffix in {".md", ".txt"}:
            text = path.read_text(encoding="utf-8").strip()
            try:
                obj = json.loads(text)
            except ValueError:
                obj = {"cause": text}
            records.append((str(obj.get("instance_id") or path.stem), obj))
        else:
            continue
        for instance_id, obj in records:
            if instance_id not in wanted:
                continue
            try:
                baselines[instance_id] = normalize_explanation(obj, instance_id)
            except ValueError as exc:
                skipped[instance_id] = str(exc)
    for instance_id in ids:
        if instance_id not in baselines and instance_id not in skipped:
            skipped[instance_id] = "explication de référence absente"
    return baselines, skipped


def build_html_payload(pair: dict[str, Any]) -> dict[str, Any]:
    return {
        "instance_id": pair["instance_id"],
        "ensemble": pair["ensemble"],
        "issue": pair["issue"],
        "candidats": pair["candidats"],
        "patch": pair["patch"],
        "A": pair["A"],
        "B": pair["B"],
        "criteres": CRITERES,
    }


def write_index(out_dir: Path, pairs: list[dict[str, Any]], set_name: str) -> None:
    items = "\n".join(
        f'      <li><a href="taches/{pair["instance_id"]}.html">{pair["instance_id"]}</a></li>'
        for pair in pairs
    )
    html = f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <title>Fiches d'annotation — {set_name}</title>
</head>
<body>
  <h1>Fiches d'annotation — {set_name}</h1>
  <p>Une fiche par tâche. Ouvrir une fiche, noter A et B, exporter le CSV.</p>
  <p><a href="grille.md">Grille de notation (1 à 5)</a></p>
  <ol>
{items}
  </ol>
</body>
</html>
"""
    write_text(out_dir / "index.html", html)


def build(args: argparse.Namespace) -> int:
    ids = read_ids(args.set)
    reports, skipped_reports = load_reports(args.reports_dir, ids)
    baselines, skipped_baselines = load_baselines(args.baseline_dir, ids)
    common = [iid for iid in ids if iid in reports and iid in baselines]
    if not common:
        raise SystemExit("Aucune paire constructible : vérifier les deux dossiers d'entrée")

    rng = random.Random(args.seed)
    pairs: list[dict[str, Any]] = []
    mapping: dict[str, Any] = {}
    skipped = {**skipped_reports, **skipped_baselines}
    for iid in common:
        try:
            task = load_task(iid)
            a1 = normalize_explanation(reports[iid]["cause"], iid)
            reference = baselines[iid]
            rendered_a1 = render_explanation(a1, iid)
            rendered_reference = render_explanation(reference, iid)
        except (KeyError, ValueError) as exc:
            skipped[iid] = f"fiche impossible : {exc}"
            continue
        order = [SOURCES[0], SOURCES[1]]
        rng.shuffle(order)
        mapping[iid] = {
            "A": order[0],
            "B": order[1],
            "graine": args.seed,
        }
        pairs.append(
            {
                "instance_id": iid,
                "ensemble": args.set,
                "A": rendered_a1 if order[0] == "A1" else rendered_reference,
                "B": rendered_reference if order[0] == "A1" else rendered_a1,
                "issue": str(task.get("problem_statement") or ""),
                "patch": str(task.get("patch") or ""),
                "candidats": reports[iid]["candidats"],
            }
        )

    if not pairs:
        raise SystemExit("Aucune paire valide après anonymisation")

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    pairs_path = out_dir / "paires.jsonl"
    write_text(
        pairs_path,
        "".join(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n" for p in pairs),
    )
    mapping_path = out_dir / "mapping.json"
    write_json(mapping_path, mapping)
    shutil.copyfile(GRILLE, out_dir / "grille.md")

    template = TEMPLATE.read_text(encoding="utf-8")
    for pair in pairs:
        payload = build_html_payload(pair)
        encoded = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
        html = template.replace("__DONNEES__", encoded).replace("__INSTANCE__", pair["instance_id"])
        write_text(out_dir / "taches" / f"{pair['instance_id']}.html", html)
    write_index(out_dir, pairs, args.set)

    manifest = {
        "date": now_iso(),
        "ensemble": args.set,
        "graine": args.seed,
        "rapports": rel(args.reports_dir),
        "references": rel(args.baseline_dir),
        "paires": len(pairs),
        "ignores": skipped,
        "sources": {
            "A1": sum(m["A"] == "A1" for m in mapping.values()),
            "reference": sum(m["A"] == "reference" for m in mapping.values()),
        },
        "sha256": {
            "paires.jsonl": sha256(pairs_path),
            "mapping.json": sha256(mapping_path),
            "annoter.html": sha256(TEMPLATE),
            "grille.md": sha256(GRILLE),
        },
    }
    write_json(out_dir / "manifeste.json", manifest)
    print(
        f"{len(pairs)} paires écrites dans {rel(out_dir)} ; "
        f"A1 en A : {manifest['sources']['A1']}, A1 en B : {manifest['sources']['reference']}"
    )
    for iid, reason in sorted(skipped.items()):
        print(f"  ignoré {iid} : {reason}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=sorted(SETS), required=True)
    parser.add_argument("--reports-dir", type=Path)
    parser.add_argument("--baseline-dir", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    args.reports_dir = args.reports_dir or DEFAULT_REPORTS[args.set]
    args.out_dir = args.out_dir or ROOT / "eval/explain_eval/outputs" / args.set
    if not args.reports_dir.is_dir():
        raise SystemExit(f"dossier de rapports absent : {args.reports_dir}")
    return build(args)


if __name__ == "__main__":
    raise SystemExit(main())
