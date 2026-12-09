"""Commande unique : régénère toutes les figures du rapport et des diapositives.

Usage (depuis la racine du dépôt) ::

    python docs/rapport/figures/generer_toutes.py

PNG et SVG sont écrits dans ``docs/rapport/figures/``. Les figures dont les résultats
ne sont pas encore publiés sont ignorées sans erreur : aucun chiffre de `final`,
d'ablation, T3' ou du kit E n'est inventé ni projeté.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
if str(DOSSIER) not in sys.path:
    sys.path.insert(0, str(DOSSIER))

import fig_ablation  # noqa: E402
import fig_ensembles  # noqa: E402
import fig_explications  # noqa: E402
import fig_localisation  # noqa: E402
import fig_paires  # noqa: E402
import fig_resultats_final  # noqa: E402
import fig_schemas  # noqa: E402
import fig_t3_donnees  # noqa: E402
import fig_t3_resultats  # noqa: E402


def _chemins(data_root: Path | None) -> dict[str, Path]:
    """Chemins par défaut, éventuellement redirigés vers un dossier de données factices."""
    from commun import chemin

    if data_root is None:
        return {
            "final": chemin("eval", "results", "final.json"),
            "ablation_dir": chemin("eval", "results"),
            "t3_stats_eval": chemin("eval", "results", "t3", "t3_stats.json"),
            "score": chemin("eval", "results", "explain", "score_2annot", "score.json"),
            "sets_dir": chemin("eval", "sets"),
            "loc200": chemin("eval", "results", "localize_bm25_loc200_resume.json"),
            "loc_pairs": chemin("eval", "results", "loc_pairs", "loc_pairs.json"),
            "paires": chemin("eval", "sets", "mined_pairs.jsonl"),
            "t3_train": chemin("data", "ft", "t3_train.jsonl"),
            "t3_val": chemin("data", "ft", "t3_val.jsonl"),
            "t3_stats_data": chemin("data", "ft", "t3_stats.json"),
        }
    return {
        "final": data_root / "eval/results/final.json",
        "ablation_dir": data_root / "eval/results",
        "t3_stats_eval": data_root / "data/t3_eval/t3_stats.json",
        "score": data_root / "data/explain_eval_test/scoring/score.json",
        "sets_dir": data_root / "eval/sets",
        "loc200": data_root / "eval/results/localize_bm25_loc200_resume.json",
        "loc_pairs": data_root / "eval/results/loc_pairs/loc_pairs.json",
        "paires": data_root / "eval/sets/mined_pairs.jsonl",
        "t3_train": data_root / "data/ft/t3_train.jsonl",
        "t3_val": data_root / "data/ft/t3_val.jsonl",
        "t3_stats_data": data_root / "data/ft/t3_stats.json",
    }


def generer_toutes(
    out_dir: str | Path | None = None,
    *,
    data_root: str | Path | None = None,
    verifier: bool = True,
) -> tuple[list[str], list[str]]:
    """Génère tout ce qui est disponible ; renvoie (produits, ignorés)."""
    sortie = Path(out_dir) if out_dir is not None else DOSSIER
    p = _chemins(Path(data_root) if data_root is not None else None)
    produits: list[str] = []
    ignores: list[str] = []

    produits.extend(fig_schemas.generer(sortie))
    produits.append(fig_localisation.generer(sortie, p["loc200"])[0].name)
    produits.append(
        fig_paires.generer(sortie, p["loc_pairs"], p["paires"], verifier=verifier)[0].name
    )
    produits.extend(
        fig_t3_donnees.generer(sortie, p["t3_train"], p["t3_val"], stats_path=p["t3_stats_data"])
    )
    produits.append(fig_ensembles.generer(sortie, p["sets_dir"], verifier=verifier)[0].name)

    differe = (
        (
            "final",
            "eval/results/final.json absent",
            lambda: fig_resultats_final.generer(sortie, p["final"]),
        ),
        (
            "ablation",
            "rapports agrégés d'ablation absents",
            lambda: fig_ablation.generer(sortie, p["ablation_dir"]),
        ),
        (
            "T3'",
            "data/t3_eval/t3_stats.json absent",
            lambda: fig_t3_resultats.generer(sortie, p["t3_stats_eval"]),
        ),
        (
            "explications",
            "score.json du kit E absent",
            lambda: fig_explications.generer(sortie, p["score"]),
        ),
    )
    for nom, raison, fonction in differe:
        resultat = fonction()
        if resultat is None:
            ignores.append(f"{nom} — {raison}")
        else:
            produits.append(Path(resultat[0]).name)
    return produits, ignores


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Régénère toutes les figures (PNG + SVG)")
    parser.add_argument("--out-dir", help="dossier de sortie (défaut : dossier des scripts)")
    parser.add_argument("--data-root", help="racine de données alternative (tests)")
    parser.add_argument(
        "--no-verifier", action="store_true", help="ne pas revérifier les empreintes figées"
    )
    args = parser.parse_args(argv)
    produits, ignores = generer_toutes(
        args.out_dir, data_root=args.data_root, verifier=not args.no_verifier
    )
    for nom in produits:
        print(f"OK       {nom}")
    for nom in ignores:
        print(f"IGNORÉ   {nom}")
    print(f"{len(produits)} figure(s) écrite(s), {len(ignores)} en attente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
