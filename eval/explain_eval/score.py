"""Scoring du kit d'évaluation des explications (mission E).

Entrées : les CSV exportés par ``annoter.html``, le ``mapping.json`` produit par
``build_kit.py`` et, optionnellement, les notes d'un juge LLM (quand elles existeront).

Traitements : désanonymisation A/B, moyennes avec IC 95 % par bootstrap, test de Wilcoxon
sur les notes appariées A1 / référence, accord inter-annotateurs (kappa de Cohen pondéré,
poids quadratiques), accord annotateur / juge, et préférence globale.

Aucune valeur n'est inventée : si les notes du juge manquent, l'accord humain / juge est
« non mesuré ». Les statistiques sont calculées en Python pur (numpy/scipy non requis).

Usage typique :
    python eval/explain_eval/score.py \
        --paires data/explain_eval_test/output/paires.jsonl \
        --mapping data/explain_eval_test/output/mapping.json \
        --csv data/explain_eval_test/annotations/*.csv \
        --sortie data/explain_eval_test/scoring
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CRITERES = ("cause", "emplacement", "preuves", "clarte")
SOURCES = ("A1", "reference")
PREFERENCE_SOURCE = {"A": "A1", "B": "reference", "egalite": "egalite"}
NOMS_CRITERES = {
    "cause": "Cause correcte",
    "emplacement": "Emplacement correct",
    "preuves": "Preuves vérifiables",
    "clarte": "Clarté",
}
BOOTSTRAP = 2000
GRAINE = 42
NOM_MESURE = "non mesuré"


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path: Path, obj: Any) -> None:
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fmt(x: Any) -> str:
    if x is None:
        return NOM_MESURE
    if isinstance(x, float):
        return f"{x:.4f}".rstrip("0").rstrip(".")
    return str(x)


def ci_texte(ci: list[float] | None) -> str:
    return NOM_MESURE if ci is None else f"[{ci[0]:.4f} ; {ci[1]:.4f}]"


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q / 100.0
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap_ci(
    values: list[float], *, seed: int = GRAINE, resamples: int = BOOTSTRAP
) -> list[float] | None:
    """IC 95 % percentile, bootstrap déterministe (graine figée)."""
    if not values:
        return None
    if len(values) == 1:
        return [values[0], values[0]]
    rng = random.Random(seed)
    n = len(values)
    means = [sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples)]
    return [round(percentile(means, 2.5), 4), round(percentile(means, 97.5), 4)]


def resume(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "moyenne": None, "ic95": None}
    return {
        "n": len(values),
        "moyenne": round(sum(values) / len(values), 4),
        "ic95": bootstrap_ci(values),
    }


def load_mapping(path: Path) -> dict[str, dict[str, str]]:
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or not obj:
        raise ValueError("mapping.json vide ou mal formé")
    for iid, entry in obj.items():
        if set(entry) != {"A", "B", "graine"}:
            raise ValueError(f"{iid} : entrée de mapping incomplète")
        if entry["A"] not in SOURCES or entry["B"] not in SOURCES or entry["A"] == entry["B"]:
            raise ValueError(f"{iid} : mapping A/B invalide")
    return obj


def load_csv(paths: list[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    required = {
        "instance_id",
        "annotateur",
        "preference",
        *[f"{c}_{k}" for c in ("A", "B") for k in CRITERES],
    }
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            absent = required - set(reader.fieldnames or [])
            if absent:
                raise ValueError(f"{path.name} : colonnes manquantes {sorted(absent)}")
            for number, raw in enumerate(reader, 2):
                row: dict[str, Any] = {
                    "instance_id": (raw.get("instance_id") or "").strip(),
                    "annotateur": (raw.get("annotateur") or "").strip(),
                    "preference": (raw.get("preference") or "").strip(),
                    "commentaire": (raw.get("commentaire") or "").strip(),
                    "fichier": path.name,
                    "ligne": number,
                }
                if row["preference"] not in PREFERENCE_SOURCE:
                    raise ValueError(
                        f"{path.name}:{number} : préférence « {row['preference']} » invalide"
                    )
                row["preference_source"] = PREFERENCE_SOURCE[row["preference"]]
                for cote in ("A", "B"):
                    row[cote] = {}
                    for critere in CRITERES:
                        value = (raw.get(f"{cote}_{critere}") or "").strip()
                        if not value.isdigit() or not 1 <= int(value) <= 5:
                            raise ValueError(
                                f"{path.name}:{number} : note {cote}_{critere} « {value} » invalide"
                            )
                        row[cote][critere] = int(value)
                rows.append(row)
    if not rows:
        raise ValueError("aucune annotation lue")
    return rows


def load_juge(path: Path | None) -> list[dict[str, Any]]:
    """Accepte un CSV au format annoter.html ou un JSONL {instance_id, notes: {...}}."""
    if path is None:
        return []
    if path.suffix.lower() == ".csv":
        rows = load_csv([path])
        for row in rows:
            row["annotateur"] = "juge_llm"
        return rows
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        obj = json.loads(line)
        iid = str(obj.get("instance_id") or "").strip()
        notes = obj.get("notes") or {}
        row: dict[str, Any] = {
            "instance_id": iid,
            "annotateur": "juge_llm",
            "preference": (obj.get("preference") or "").strip() or "egalite",
            "commentaire": str(obj.get("commentaire") or ""),
            "fichier": path.name,
            "ligne": number,
        }
        if row["preference"] not in PREFERENCE_SOURCE:
            raise ValueError(f"{path.name}:{number} : préférence juge invalide")
        row["preference_source"] = PREFERENCE_SOURCE[row["preference"]]
        for cote in ("A", "B"):
            row[cote] = {}
            for critere in CRITERES:
                value = notes.get(f"{cote}_{critere}")
                if value is None or not 1 <= int(value) <= 5:
                    raise ValueError(f"{path.name}:{number} : note juge {cote}_{critere} invalide")
                row[cote][critere] = int(value)
        rows.append(row)
    return rows


def desanonymiser(
    rows: list[dict[str, Any]], mapping: dict[str, dict[str, str]]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        iid = row["instance_id"]
        if iid not in mapping:
            raise ValueError(f"{row['fichier']}:{row['ligne']} : {iid} absent du mapping")
        if not row["annotateur"]:
            raise ValueError(f"{row['fichier']}:{row['ligne']} : annotateur manquant")
        entry = mapping[iid]
        cote_par_source = {entry["A"]: "A", entry["B"]: "B"}
        scores = {source: dict(row[cote_par_source[source]]) for source in SOURCES}
        out.append(
            {
                **row,
                "scores": scores,
                "preference_source": (
                    entry[row["preference"]] if row["preference"] in ("A", "B") else "egalite"
                ),
            }
        )
    return out


def wilcoxon(differences: list[float]) -> dict[str, Any]:
    """Test de Wilcoxon signé bilatéral sur des différences appariées.

    Méthode exacte (énumération des 2^n signes) pour n <= 20, approximation normale
    avec correction de continuité au-delà. Les égalités sont exclues ; les ex aequo
    reçoivent leur rang moyen.
    """
    diffs = [d for d in differences if d != 0]
    n = len(diffs)
    if n == 0:
        return {"n": 0, "W_plus": None, "z": None, "p": None, "methode": NOM_MESURE}
    ordered = sorted(enumerate(diffs), key=lambda item: abs(item[1]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(ordered[j + 1][1]) == abs(ordered[i][1]):
            j += 1
        average = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[ordered[k][0]] = average
        i = j + 1
    w_plus = sum(rank for rank, diff in zip(ranks, diffs, strict=True) if diff > 0)
    mu = sum(ranks) / 2.0
    if n <= 20:
        reach: dict[float, int] = {0.0: 1}
        for rank in ranks:
            nxt: dict[float, int] = defaultdict(int)
            for total, count in reach.items():
                nxt[total] += count
                nxt[total + rank] += count
            reach = nxt
        total = 2**n
        seuil = abs(w_plus - mu) - 1e-9
        p = min(1.0, sum(c for s, c in reach.items() if abs(s - mu) >= seuil) / total)
        methode = "exact (énumération des signes)"
        z = None
    else:
        variance = sum(r * r for r in ranks) / 4.0
        z_stat = (abs(w_plus - mu) - 0.5) / math.sqrt(variance)
        z = round(z_stat, 4)
        p = math.erfc(z_stat / math.sqrt(2.0))
        methode = "normale avec correction de continuité"
    return {
        "n": n,
        "W_plus": round(w_plus, 4),
        "z": z,
        "p": round(p, 4),
        "methode": methode,
    }


def kappa(a: list[int], b: list[int], *, pondere: bool = True) -> dict[str, Any]:
    """Cohen kappa, poids quadratiques par défaut (catégories 1 à 5)."""
    if len(a) != len(b) or not a:
        return {"n": 0, "kappa": None, "accord_observe": None, "accord_attendu": None}
    n = len(a)
    categories = range(1, 6) if pondere else sorted(set(a) | set(b))
    matrice = defaultdict(int)
    for x, y in zip(a, b, strict=True):
        matrice[(x, y)] += 1
    total_a = {i: sum(v for (x, _), v in matrice.items() if x == i) for i in categories}
    total_b = {i: sum(v for (_, y), v in matrice.items() if y == i) for i in categories}

    def poids(x: int, y: int) -> float:
        if not pondere:
            return 1.0 if x == y else 0.0
        return 1.0 - ((x - y) / 4.0) ** 2

    observe = sum(poids(x, y) * v for (x, y), v in matrice.items()) / n
    attendu = sum(poids(x, y) * total_a[x] * total_b[y] for x in categories for y in categories) / (
        n * n
    )
    denom = 1.0 - attendu
    value = (observe - attendu) / denom if denom > 1e-12 else None
    return {
        "n": n,
        "kappa": None if value is None else round(value, 4),
        "accord_observe": round(observe, 4),
        "accord_attendu": round(attendu, 4),
    }


def notes_par_groupe(rows: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, dict[str, int]]]]:
    """{annotateur: {instance_id: {source: {critere: note}}}}."""
    groupes: dict[str, dict[str, dict[str, dict[str, int]]]] = defaultdict(dict)
    for row in rows:
        key = row["annotateur"]
        if row["instance_id"] in groupes[key]:
            raise ValueError(f"annotation en double : {key} / {row['instance_id']}")
        groupes[key][row["instance_id"]] = row["scores"]
    return dict(groupes)


def agrege_par_tache(
    groupes: dict[str, dict[str, dict[str, dict[str, int]]]],
) -> dict[str, dict[str, dict[str, float]]]:
    """Moyenne des annotateurs pour chaque tache, source et critere."""
    ids = sorted({iid for notes in groupes.values() for iid in notes})
    out: dict[str, dict[str, dict[str, float]]] = {}
    for iid in ids:
        values: dict[str, dict[str, list[int]]] = {
            source: {critere: [] for critere in CRITERES} for source in SOURCES
        }
        for notes in groupes.values():
            if iid not in notes:
                continue
            for source in SOURCES:
                for critere in CRITERES:
                    values[source][critere].append(notes[iid][source][critere])
        out[iid] = {
            source: {
                critere: sum(vals) / len(vals) if vals else 0.0 for critere, vals in valeurs.items()
            }
            for source, valeurs in values.items()
        }
    return out


def calculer(
    rows: list[dict[str, Any]], mapping: dict[str, dict[str, str]], juge: list[dict[str, Any]]
) -> dict[str, Any]:
    groupes = notes_par_groupe(rows)
    groupes_juge = notes_par_groupe(juge) if juge else {}
    annotateurs = sorted(groupes)
    agrege = agrege_par_tache(groupes)
    ids = sorted(agrege)

    notes_agregees = {
        source: {
            critere: resume([agrege[iid][source][critere] for iid in ids]) for critere in CRITERES
        }
        for source in SOURCES
    }
    notes_par_annotateur = {
        annotateur: {
            source: {
                critere: resume([notes[iid][source][critere] for iid in sorted(notes)])
                for critere in CRITERES
            }
            for source in SOURCES
        }
        for annotateur, notes in groupes.items()
    }

    wilcoxon_agrege = {
        critere: wilcoxon(
            [agrege[iid]["A1"][critere] - agrege[iid]["reference"][critere] for iid in ids]
        )
        for critere in CRITERES
    }
    wilcoxon_par_annotateur = {
        annotateur: {
            critere: wilcoxon(
                [
                    notes[iid]["A1"][critere] - notes[iid]["reference"][critere]
                    for iid in sorted(notes)
                ]
            )
            for critere in CRITERES
        }
        for annotateur, notes in groupes.items()
    }

    # Accord inter-annotateurs : kappa pondéré moyen sur les paires d'annotateurs humains.
    accord_annotateurs: dict[str, Any] = {}
    for critere in CRITERES:
        resultats = []
        for gauche, droite in combinations(annotateurs, 2):
            communs = sorted(set(groupes[gauche]) & set(groupes[droite]))
            resultats.append(
                kappa(
                    [groupes[gauche][iid]["A1"][critere] for iid in communs],
                    [groupes[droite][iid]["A1"][critere] for iid in communs],
                )
            )
            resultats.append(
                kappa(
                    [groupes[gauche][iid]["reference"][critere] for iid in communs],
                    [groupes[droite][iid]["reference"][critere] for iid in communs],
                )
            )
        valides = [r["kappa"] for r in resultats if r["kappa"] is not None]
        accord_annotateurs[critere] = {
            "paires": len(resultats) // 2,
            "kappa_moyen": round(sum(valides) / len(valides), 4) if valides else None,
            "detail": resultats,
        }

    # Accord humain / juge LLM : le juge est traité comme un annotateur supplémentaire.
    accord_juge: dict[str, Any] = {}
    if not groupes_juge:
        accord_juge = {critere: {"kappa_moyen": None, "detail": []} for critere in CRITERES}
    else:
        juge_notes = groupes_juge["juge_llm"]
        for critere in CRITERES:
            resultats = []
            for annotateur in annotateurs:
                communs = sorted(set(groupes[annotateur]) & set(juge_notes))
                for source in SOURCES:
                    resultats.append(
                        {
                            "annotateur": annotateur,
                            "source": source,
                            **kappa(
                                [groupes[annotateur][iid][source][critere] for iid in communs],
                                [juge_notes[iid][source][critere] for iid in communs],
                            ),
                        }
                    )
            valides = [r["kappa"] for r in resultats if r["kappa"] is not None]
            accord_juge[critere] = {
                "kappa_moyen": round(sum(valides) / len(valides), 4) if valides else None,
                "detail": resultats,
            }

    # Préférence globale (désanonymisée) et accord simple si plusieurs annotateurs.
    compte = {source: 0 for source in (*SOURCES, "egalite")}
    preference_par_annotateur: dict[str, dict[str, int]] = {}
    for annotateur in groupes:
        local = {source: 0 for source in (*SOURCES, "egalite")}
        for row in rows:
            if row["annotateur"] == annotateur:
                local[row["preference_source"]] += 1
                compte[row["preference_source"]] += 1
        preference_par_annotateur[annotateur] = local
    paires_preference = []
    for gauche, droite in combinations(annotateurs, 2):
        a = {
            row["instance_id"]: row["preference_source"]
            for row in rows
            if row["annotateur"] == gauche
        }
        b = {
            row["instance_id"]: row["preference_source"]
            for row in rows
            if row["annotateur"] == droite
        }
        communs = sorted(set(a) & set(b))
        paires_preference.append(
            kappa([a[iid] for iid in communs], [b[iid] for iid in communs], pondere=False)
        )

    return {
        "date": now_iso(),
        "graine_bootstrap": GRAINE,
        "resamples": BOOTSTRAP,
        "annotateurs": annotateurs,
        "n_annotations": len(rows),
        "n_taches": len(ids),
        "juge_present": bool(groupes_juge),
        "notes": {"agrege": notes_agregees, "par_annotateur": notes_par_annotateur},
        "wilcoxon": {"agrege": wilcoxon_agrege, "par_annotateur": wilcoxon_par_annotateur},
        "accord_annotateurs": accord_annotateurs,
        "accord_juge": accord_juge,
        "preference": {
            "comptage": compte,
            "par_annotateur": preference_par_annotateur,
            "accord": paires_preference or None,
        },
        "limites": [
            "Les notes sont celles des CSV fournis ; score.py ne génère aucune annotation.",
            "Les IC 95 % sont des bootstrap percentiles (graine 42, 2000 rééchantillonnages).",
            "Wilcoxon porte sur A1 moins référence, après désanonymisation ; un p élevé "
            "n'établit pas une égalité.",
            "L'accord juge est non mesuré tant que le CSV/JSONL du juge LLM n'est pas fourni.",
            "Les comparaisons par critère ne sont pas corrigées pour la multiplicité : "
            "elles sont descriptives.",
        ],
    }


def markdown(resultat: dict[str, Any]) -> str:
    lignes = [
        "# Scoring du kit d'évaluation des explications",
        "",
        f"Date : {resultat['date']}. Tâches : {resultat['n_taches']}, annotations : "
        f"{resultat['n_annotations']}, annotateurs : "
        f"{', '.join(resultat['annotateurs']) or 'aucun'}.",
        "",
        "Les différences du test de Wilcoxon sont `A1 - référence`. "
        "Une valeur positive favorise A1.",
        "",
        "## Notes agrégées (moyenne des annotateurs par tâche)",
        "",
        "| Source | Critère | n | Moyenne | IC 95 % |",
        "|---|---|---:|---:|---|",
    ]
    for source in SOURCES:
        for critere in CRITERES:
            s = resultat["notes"]["agrege"][source][critere]
            lignes.append(
                f"| {source} | {NOMS_CRITERES[critere]} | {s['n']} | {fmt(s['moyenne'])} "
                f"| {ci_texte(s['ic95'])} |"
            )
    lignes.extend(
        [
            "",
            "## Test de Wilcoxon apparié (agrégé)",
            "",
            "| Critère | n | W+ | z | p | Méthode |",
            "|---|---:|---:|---:|---:|---|",
        ]
    )
    for critere in CRITERES:
        w = resultat["wilcoxon"]["agrege"][critere]
        lignes.append(
            f"| {NOMS_CRITERES[critere]} | {w['n']} | {fmt(w['W_plus'])} | {fmt(w['z'])} "
            f"| {fmt(w['p'])} | {fmt(w['methode'])} |"
        )
    lignes.extend(
        [
            "",
            "## Accord inter-annotateurs (kappa pondéré, poids quadratiques)",
            "",
            "| Critère | Paires | Kappa moyen |",
            "|---|---:|---:|",
        ]
    )
    for critere in CRITERES:
        k = resultat["accord_annotateurs"][critere]
        lignes.append(f"| {NOMS_CRITERES[critere]} | {k['paires']} | {fmt(k['kappa_moyen'])} |")
    lignes.extend(["", "## Accord annotateur / juge LLM", ""])
    if resultat["juge_present"]:
        lignes.extend(["| Critère | Kappa moyen |", "|---|---:|"])
        for critere in CRITERES:
            lignes.append(
                f"| {NOMS_CRITERES[critere]} | "
                f"{fmt(resultat['accord_juge'][critere]['kappa_moyen'])} |"
            )
    else:
        lignes.append("Non mesuré : aucune note de juge LLM fournie.")
    lignes.extend(
        [
            "",
            "## Préférence globale désanonymisée",
            "",
            "| Source préférée | Nombre |",
            "|---|---:|",
        ]
    )
    for source, count in resultat["preference"]["comptage"].items():
        lignes.append(f"| {source} | {count} |")
    lignes.extend(["", "## Limites", ""])
    lignes.extend(f"- {limite}" for limite in resultat["limites"])
    lignes.append("")
    return "\n".join(lignes)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paires", type=Path, required=True, help="paires.jsonl de build_kit.py")
    parser.add_argument("--mapping", type=Path, help="mapping.json (défaut : au côté de --paires)")
    parser.add_argument(
        "--csv", type=Path, nargs="+", required=True, help="CSV exportés par annoter.html"
    )
    parser.add_argument(
        "--juge", type=Path, help="CSV ou JSONL des notes du juge LLM, quand elles existeront"
    )
    parser.add_argument(
        "--sortie", type=Path, required=True, help="dossier de sortie pour score.json / score.md"
    )
    args = parser.parse_args()
    args.mapping = args.mapping or args.paires.parent / "mapping.json"

    try:
        mapping = load_mapping(args.mapping)
        rows = desanonymiser(load_csv(args.csv), mapping)
        juge = desanonymiser(load_juge(args.juge), mapping) if args.juge else []
        resultat = calculer(rows, mapping, juge)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"erreur : {exc}") from exc

    resultat["fichiers"] = {
        "paires": str(args.paires),
        "mapping": str(args.mapping),
        "csv": [str(p) for p in args.csv],
        "juge": str(args.juge) if args.juge else None,
        "sha256": {
            "paires.jsonl": sha256(args.paires),
            "mapping.json": sha256(args.mapping),
            **{p.name: sha256(p) for p in args.csv},
            **({args.juge.name: sha256(args.juge)} if args.juge else {}),
        },
    }
    write_json(args.sortie / "score.json", resultat)
    write_text(args.sortie / "score.md", markdown(resultat))
    print(
        f"score écrit dans {args.sortie} — {resultat['n_taches']} tâches, "
        f"{resultat['n_annotations']} annotations, "
        f"juge : {'oui' if resultat['juge_present'] else 'non mesuré'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
