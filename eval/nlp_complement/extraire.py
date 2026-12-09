"""Complément NLP (EXPLORATOIRE) — étape 0 : extraction des symboles de loc200.

Pour chaque tâche mesurée de ``loc200`` (199, la tâche exclue pour taille reste exclue) :
clone léger au commit de base, index ``RepoIndex(exclude_tests=True)`` (réglage v4, code de
l'agent gelé appelé tel quel, sans modification), puis écriture d'un extrait compressé :
issue, fichiers et lignes modifiés par le patch de référence (vérité terrain : localisation
seulement), symboles indexés (identifiant, fichier, lignes, signature, docstring, code). Le patch
lui-même et les tests ne sont pas écrits dans l'extrait. Le rang v4 du fichier cible est recalculé
pour vérifier que l'extraction reproduit la mesure publiée. Le clone est supprimé ensuite.

Reprenable (les extraits présents sont sautés). Environnement principal (.venv) :

    .venv/Scripts/python -u -m eval.nlp_complement.extraire >> data/nlp_complement/extraction.log
"""

from __future__ import annotations

import gzip
import json
import re
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from eval.localize_bm25 import _rm_tree, checkout, clone_light, evaluate, gold_files, load_tasks

from autodebug.indexer import RepoIndex

ROOT = Path(__file__).resolve().parents[2]
V4 = ROOT / "eval" / "results" / "localize_bm25_loc200_v4.json"
OUT = ROOT / "data" / "nlp_complement" / "symboles"
CLONES = ROOT / "data" / "nlp_complement" / "clones"
MIN_FREE_GB = 20.0
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
FILE = re.compile(r"^diff --git a/(\S+) b/")


def lignes_modifiees(patch: str) -> dict[str, list[int]]:
    """Lignes de l'ancien fichier touchées par le patch (suppressions et points d'insertion)."""
    out: dict[str, set[int]] = defaultdict(set)
    fichier, ancien = None, 0
    for ligne in patch.splitlines():
        m = FILE.match(ligne)
        if m:
            fichier = m.group(1)
            continue
        h = HUNK.match(ligne)
        if h:
            ancien = int(h.group(1))
            continue
        if fichier is None or ligne.startswith(("---", "+++")):
            continue
        if ligne.startswith("-"):
            out[fichier].add(ancien)
            ancien += 1
        elif ligne.startswith("+"):
            out[fichier].update({max(1, ancien - 1), ancien})
        elif ligne.startswith(" "):
            ancien += 1
    return {f: sorted(v) for f, v in out.items()}


def main() -> int:
    v4 = json.loads(V4.read_text(encoding="utf-8"))
    rang_v4 = {t["instance_id"]: t["rank"] for t in v4["taches"]}
    ids = sorted(rang_v4)
    taches = load_tasks(ids)
    OUT.mkdir(parents=True, exist_ok=True)
    par_depot: dict[str, list[str]] = defaultdict(list)
    for iid in ids:
        if not (OUT / f"{iid}.json.gz").exists():
            par_depot[taches[iid]["repo"]].append(iid)
    total = sum(len(v) for v in par_depot.values())
    print(f"à extraire : {total} tâches, {len(par_depot)} dépôts", flush=True)
    fait = 0
    for depot, tids in par_depot.items():
        if shutil.disk_usage(ROOT).free / 1e9 < MIN_FREE_GB:
            print("ARRÊT DISQUE", flush=True)
            return 3
        clone = CLONES / depot.replace("/", "__")
        try:
            clone_light(depot, clone)
            for iid in tids:
                t0 = time.perf_counter()
                tache = taches[iid]
                checkout(clone, tache["base_commit"])
                index = RepoIndex(clone, exclude_tests=True)
                index.build()
                rang = evaluate(index, tache)["best_rank"]
                cibles = gold_files(tache["patch"])
                lignes = {f: v for f, v in lignes_modifiees(tache["patch"]).items() if f in cibles}
                extrait: dict[str, Any] = {
                    "instance_id": iid,
                    "repo": depot,
                    "issue": tache["problem_statement"] or "",
                    "cibles_fichiers": cibles,
                    "cibles_lignes": lignes,
                    "rang_v4_publie": rang_v4[iid],
                    "rang_v4_recalcule": rang,
                    "symboles": [
                        {
                            k: getattr(s, k)
                            for k in (
                                "id",
                                "kind",
                                "file",
                                "start_line",
                                "end_line",
                                "signature",
                                "docstring",
                                "code",
                            )
                        }
                        for s in (index.symbols[i] for i in sorted(index.symbols))
                    ],
                }
                tmp = OUT / f"{iid}.json.gz.tmp"
                with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                    json.dump(extrait, fh, ensure_ascii=False)
                tmp.replace(OUT / f"{iid}.json.gz")
                fait += 1
                print(
                    f"{fait}/{total} {iid} : {len(extrait['symboles'])} symboles, "
                    f"rang v4 {rang} (publié {rang_v4[iid]}) {time.perf_counter() - t0:.0f} s",
                    flush=True,
                )
        except Exception as exc:  # consigné ; la relance reprend
            print(f"ECHEC {depot} : {type(exc).__name__}: {str(exc)[:200]}", flush=True)
        finally:
            _rm_tree(clone)
    print(f"fin : {fait}/{total}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
