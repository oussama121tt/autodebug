"""Test fonctionnel du kit E sur les sorties de `dev_easy` uniquement.

Aucun appel LLM, aucun GPU, aucun Podman : les explications de référence et les annotations
sont des **fixtures factices générées localement**, uniquement pour vérifier que la chaîne
`build_kit.py` → `annoter.html` → `score.py` fonctionne hors ligne et de façon déterministe.
Les statistiques produites par ce test ne sont **pas** des résultats publiables.

    python eval/explain_eval/selftest.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import subprocess
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(HERE)]

import build_kit  # noqa: E402

REPORTS = ROOT / "eval/results/dev_easy_f3_secours+fenetres+repro"
CRITERES = build_kit.CRITERES


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  OK — {message}")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_fixtures(ids: list[str], baseline_dir: Path) -> None:
    """Explications de référence factices, dérivées des seules fiches A1 de dev_easy."""
    baseline_dir.mkdir(parents=True, exist_ok=True)
    (baseline_dir / "LISEZ-MOI.txt").write_text(
        "FIXTURE DE TEST — générée par selftest.py pour valider le kit E. "
        "Ce n'est pas une sortie de l'autre agent ni une mesure.\n",
        encoding="utf-8",
    )
    lignes = []
    for iid in ids:
        report = json.loads((REPORTS / f"{iid}.json").read_text(encoding="utf-8"))
        fiche = report["a1"]["cause"]
        if isinstance(fiche, str):
            fiche = {"cause": fiche}
        symbole = str(fiche.get("symbol") or "symbole_non_fourni")
        fichier = str(fiche.get("file") or "fichier_non_fourni")
        ligne = fiche.get("line")
        lignes.append(
            {
                "instance_id": iid,
                "cause": (
                    f"La correction porte sur {symbole} dans {fichier} : le cas décrit par "
                    "l'issue n'est pas traité par la branche concernée."
                ),
                "file": fichier,
                "symbol": symbole,
                "line": ligne,
                "evidence": [
                    {
                        "file": fichier,
                        "line": ligne,
                        "note": "Emplacement identifié à partir de la fiche de test.",
                    }
                ],
            }
        )
    (baseline_dir / "baselines_factices.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in lignes),
        encoding="utf-8",
        newline="\n",
    )


def make_annotations(paires: Path, dossier: Path) -> tuple[Path, Path, Path]:
    """Deux annotateurs factices et un juge factice, tous déterministes (graine 42)."""
    dossier.mkdir(parents=True, exist_ok=True)
    paires_rows = [json.loads(line) for line in paires.read_text(encoding="utf-8").splitlines()]
    entetes = ["instance_id", "annotateur", "preference", "commentaire", "horodatage"]
    entetes += [f"{cote}_{critere}" for cote in ("A", "B") for critere in CRITERES]
    chemins = []
    for annotateur, decalage in (("annotateur_1", 0), ("annotateur_2", 1)):
        rng = random.Random(42 + decalage)
        chemin = dossier / f"{annotateur}.csv"
        with chemin.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(entetes)
            for pair in paires_rows:
                notes = {
                    cote: {critere: rng.randint(1, 5) for critere in CRITERES}
                    for cote in ("A", "B")
                }
                moyenne_a = sum(notes["A"].values()) / len(CRITERES)
                moyenne_b = sum(notes["B"].values()) / len(CRITERES)
                if moyenne_a > moyenne_b + 0.5:
                    preference = "A"
                elif moyenne_b > moyenne_a + 0.5:
                    preference = "B"
                else:
                    preference = "egalite"
                writer.writerow(
                    [
                        pair["instance_id"],
                        annotateur,
                        preference,
                        "annotation factice de test",
                        "2026-11-25T00:00:00Z",
                        *[notes[cote][critere] for cote in ("A", "B") for critere in CRITERES],
                    ]
                )
        chemins.append(chemin)
    rng = random.Random(99)
    juge_lignes = []
    for pair in paires_rows:
        notes = {
            f"{cote}_{critere}": rng.randint(1, 5) for cote in ("A", "B") for critere in CRITERES
        }
        juge_lignes.append(
            {
                "instance_id": pair["instance_id"],
                "notes": notes,
                "preference": "A",
                "commentaire": "juge factice de test",
            }
        )
    juge = dossier / "juge_factice.jsonl"
    juge.write_text(
        "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in juge_lignes),
        encoding="utf-8",
        newline="\n",
    )
    return chemins[0], chemins[1], juge


def run_score(
    *, paires: Path, mapping: Path, csvs: list[Path], sortie: Path, juge: Path | None
) -> None:
    commande = [
        sys.executable,
        str(HERE / "score.py"),
        "--paires",
        str(paires),
        "--mapping",
        str(mapping),
        "--csv",
        *[str(p) for p in csvs],
        "--sortie",
        str(sortie),
    ]
    if juge is not None:
        commande += ["--juge", str(juge)]
    resultat = subprocess.run(commande, capture_output=True, text=True)
    if resultat.returncode != 0:
        raise AssertionError(f"score.py a échoué : {resultat.stdout}\n{resultat.stderr}")


def main() -> int:
    tmp_root = Path(tempfile.gettempdir())
    print("TEST FONCTIONNEL — kit E sur dev_easy (données factices, non publiable)")
    with tempfile.TemporaryDirectory(prefix="explain_eval_selftest_", dir=tmp_root) as tmp:
        base = Path(tmp)
        ids = build_kit.read_ids("dev_easy")
        disponibles = []
        for iid in ids:
            path = REPORTS / f"{iid}.json"
            if not path.is_file():
                continue
            a1 = (json.loads(path.read_text(encoding="utf-8")).get("a1") or {}).get("cause")
            if a1:
                disponibles.append(iid)
        check(len(disponibles) >= 2, f"{len(disponibles)} rapports dev_easy avec fiche A1")
        ids = disponibles

        baseline_dir = base / "baseline_explain_factice"
        make_fixtures(ids, baseline_dir)

        sorties = []
        for name in ("test_a", "test_b"):
            args = Namespace(
                set="dev_easy",
                reports_dir=REPORTS,
                baseline_dir=baseline_dir,
                out_dir=base / name,
                seed=42,
            )
            build_kit.build(args)
            sorties.append(base / name)

        paires_a, paires_b = (s / "paires.jsonl" for s in sorties)
        mapping_a, mapping_b = (s / "mapping.json" for s in sorties)
        check(digest(paires_a) == digest(paires_b), "build_kit déterministe avec la graine 42")
        check(digest(mapping_a) == digest(mapping_b), "mapping déterministe avec la graine 42")
        manifeste = json.loads((sorties[0] / "manifeste.json").read_text(encoding="utf-8"))
        check(manifeste["paires"] == len(ids), f"{manifeste['paires']} paires générées")
        check(
            manifeste["sources"]["A1"] + manifeste["sources"]["reference"] == len(ids),
            "chaque paire a une source A1 en A ou en B",
        )
        rows = [json.loads(line) for line in paires_a.read_text(encoding="utf-8").splitlines()]
        interdits = ("A1", "A0", "baseline", "llama-server", "agent évalué", "version de référence")
        fuite = [r["instance_id"] for r in rows if any(m in r["A"] + r["B"] for m in interdits)]
        check(not fuite, "aucune mention de source dans les fiches A/B")
        check(all(r["patch"] and r["issue"] for r in rows), "issue et patch joints à chaque paire")
        htmls = sorted((sorties[0] / "taches").glob("*.html"))
        check(len(htmls) == len(ids), "une page HTML par tâche")
        page = htmls[0].read_text(encoding="utf-8")
        check(
            "__DONNEES__" not in page and "__INSTANCE__" not in page,
            "template HTML entièrement substitué",
        )
        check(
            "<script src=" not in page and "http://" not in page and "https://" not in page,
            "page HTML hors ligne",
        )
        check("Exporter CSV" in page, "export CSV présent dans la feuille d'annotation")

        csv1, csv2, juge = make_annotations(paires_a, base / "annotations")

        run_score(
            paires=paires_a,
            mapping=mapping_a,
            csvs=[csv1],
            sortie=base / "score_sans_juge",
            juge=None,
        )
        sans_juge = json.loads(
            (base / "score_sans_juge" / "score.json").read_text(encoding="utf-8")
        )
        check(sans_juge["juge_present"] is False, "accord juge non mesuré sans notes de juge")
        check(
            all(sans_juge["accord_juge"][c]["kappa_moyen"] is None for c in CRITERES),
            "kappa juge = non mesuré sans notes de juge",
        )
        check(
            "Non mesuré" in (base / "score_sans_juge" / "score.md").read_text(encoding="utf-8"),
            "rapport score.md explicite",
        )

        run_score(
            paires=paires_a,
            mapping=mapping_a,
            csvs=[csv1, csv2],
            sortie=base / "score_avec_juge",
            juge=juge,
        )
        avec_juge = json.loads(
            (base / "score_avec_juge" / "score.json").read_text(encoding="utf-8")
        )
        check(avec_juge["juge_present"] is True, "notes du juge prises en charge")
        check(
            avec_juge["n_taches"] == len(ids) and avec_juge["n_annotations"] == 2 * len(ids),
            "désanonymisation complète",
        )
        check(
            all(0.0 <= avec_juge["wilcoxon"]["agrege"][c]["p"] <= 1.0 for c in CRITERES),
            "p-valeurs de Wilcoxon dans [0, 1]",
        )
        check(
            all(avec_juge["accord_juge"][c]["kappa_moyen"] is not None for c in CRITERES),
            "kappa humain / juge calculé quand les notes existent",
        )
        check(
            all(
                avec_juge["notes"]["agrege"][s][c]["ic95"] is not None
                for s in ("A1", "reference")
                for c in CRITERES
            ),
            "IC 95 % calculés pour les quatre critères des deux sources",
        )
    print("TEST FONCTIONNEL OK — statistiques factices, non publiable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
