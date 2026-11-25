"""Validation du harnais SANS LLM : patch de référence -> résolu, patch vide -> non résolu.

Pour chaque tâche de dev_easy : un conteneur, installation selon ``SpecHarness`` (harnais corrigé),
contrôle référence / vide (même fonction que les passes : ``e4_night.controle_environnement``).
Les images doivent déjà être présentes (sinon la tâche est retéléchargée). Un seul consommateur
Podman à la fois : ne pas lancer pendant une passe.

Reprise : le résultat est réécrit après chaque tâche ; les tâches déjà mesurées sont sautées.

Usage : python -m eval.valider_harnais              (les 40 : invalides d'abord)
        python -m eval.valider_harnais --invalides  (seulement les invalides des passes)
Sortie : eval/results/validation_harnais.json et .md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
SET_FILE = ROOT / "eval" / "sets" / "dev_easy.txt"
OUT = RES / "validation_harnais.json"
PASSE_AVANT = RES / "dev_easy_f3_secours+fenetres"  # passe 1 : ancien harnais, 40 tâches
SEUIL = 0.15


def invalides_avant() -> set[str]:
    return {
        p.stem
        for p in PASSE_AVANT.glob("*.json")
        if json.loads(p.read_text(encoding="utf-8")).get("env_invalide")
    }


def resume(lignes: dict[str, dict], ids: list[str], avant: set[str]) -> dict:
    """Taux d'environnements valides parmi les tâches mesurées (règle des passes et stricte)."""
    faites = [i for i in ids if i in lignes]
    valides = [i for i in faites if not lignes[i].get("env_invalide", True)]
    stricts = [i for i in faites if lignes[i].get("env_strict_valide")]
    n = len(faites)
    return {
        "mesurees": n,
        "total": len(ids),
        "valides": len(valides),
        "valides_stricts": len(stricts),
        "taux_invalides": None if not n else round(1 - len(valides) / n, 3),
        "invalides_avant": len([i for i in faites if i in avant]),
        "recuperees": sorted(i for i in valides if i in avant),
        "nouvelles_invalides": sorted(i for i in faites if i not in avant and i not in valides),
        "encore_invalides": sorted(i for i in faites if i not in valides),
    }


def markdown(r: dict, lignes: dict[str, dict]) -> str:
    taux = "non mesuré" if r["taux_invalides"] is None else f"{r['taux_invalides']:.0%}"
    md = [
        "# Validation du harnais corrigé sur dev_easy (sans LLM)",
        "",
        "Critère de validité : tous les FAIL_TO_PASS passent avec le patch de référence ET aucun",
        "ne passe sans patch (PASS_TO_PASS en échec avec la référence exclus ; « strict » : aucun",
        "à exclure).",
        "",
        "dev_easy a tourné avec l'ancienne installation, le final tourne avec la nouvelle : les",
        "taux d'environnements valides des deux ne sont pas directement comparables.",
        "",
        f"- tâches mesurées : {r['mesurees']}/{r['total']}",
        f"- valides : {r['valides']} (règle stricte : {r['valides_stricts']})",
        f"- taux d'invalides : {taux} (seuil visé : {SEUIL:.0%})",
        f"- récupérées (invalides avec l'ancien harnais) : {len(r['recuperees'])}",
        f"- nouvelles invalides (valides avec l'ancien harnais) : {len(r['nouvelles_invalides'])}",
        "",
        "| Tâche | Avant | Après | Référence F2P | Référence P2P | F2P sans patch | Raison |",
        "|---|---|---|---|---|---|---|",
    ]
    for iid, row in lignes.items():
        c = row.get("controle") or {}
        d = c.get("reference_detail") or {}
        vide = c.get("vide_f2p_passent")
        md.append(
            f"| {iid} | {'invalide' if row.get('avant_invalide') else 'valide'} "
            f"| {'invalide' if row.get('env_invalide', True) else 'valide'} "
            f"| {d.get('f2p_passent')}/{d.get('f2p_total')} "
            f"| {d.get('p2p_passent')}/{d.get('p2p_total')} "
            f"| {'non mesuré' if vide is None else vide} "
            f"| {row.get('erreur') or d.get('raison') or ''} |"
        )
    return "\n".join(md) + "\n"


def mesurer(iid: str) -> dict:
    from eval.e4_night import (
        MEM_LIMIT,
        client,
        controle_environnement,
        has_image,
        image_of,
        remove_container,
        slug,
    )
    from eval.swe_harness import SpecHarness, load_task

    from autodebug.sandbox_podman import PodmanSandbox, pull_image

    cl = client()
    task = load_task(iid)
    image = image_of(task)
    if not has_image(cl, image):
        pull_image(task["docker_image"])
    name = f"valid-h-{slug(iid)}"
    remove_container(cl, name)
    sb = PodmanSandbox(image, client=cl, name=name, network="bridge", mem_limit=MEM_LIMIT)
    t0 = time.perf_counter()
    try:
        h = SpecHarness(sb, task)
        row: dict = {"harnais_install_rc": h.setup(), "reseau_coupe": h.network_cut}
        if h.install_note:
            row["harnais_install_note"] = h.install_note
        if row["harnais_install_rc"]:
            row["harnais_install_tail"] = getattr(h, "install_tail", "")
        champs, _ = controle_environnement(h, task)
        row.update(champs)
    finally:
        sb.close()
    row["duree_s"] = round(time.perf_counter() - t0, 1)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--invalides", action="store_true", help="seulement les invalides des passes")
    a = ap.parse_args()
    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    avant = invalides_avant()
    ids = sorted(ids, key=lambda i: i not in avant)  # invalides d'abord, ordre du fichier gardé
    if a.invalides:
        ids = [i for i in ids if i in avant]
    lignes = json.loads(OUT.read_text(encoding="utf-8"))["taches"] if OUT.exists() else {}
    for n, iid in enumerate(ids, start=1):
        if iid not in lignes or "erreur" in lignes[iid]:
            try:
                lignes[iid] = mesurer(iid)
            except Exception as exc:  # erreur d'infrastructure : consignée, refaite à la reprise
                lignes[iid] = {"erreur": f"{type(exc).__name__}: {str(exc)[:200]}"}
            lignes[iid]["avant_invalide"] = iid in avant
        etat = "invalide" if lignes[iid].get("env_invalide", True) else "valide"
        print(f"[{n}/{len(ids)}] {iid} : {etat}", flush=True)
        tous = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
        r = resume(lignes, tous, avant)
        OUT.write_text(
            json.dumps({"resume": r, "taches": lignes}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        OUT.with_suffix(".md").write_text(markdown(r, lignes), encoding="utf-8", newline="\n")
    print(json.dumps(resume(lignes, ids, avant), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
