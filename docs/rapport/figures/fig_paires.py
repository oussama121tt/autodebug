"""Paires minées : tableau stratifié par nombre de fichiers cibles."""

from __future__ import annotations

from pathlib import Path

from commun import (
    chemin,
    empreinte,
    lire_json,
    note,
    nouvelle_figure,
    pourcentage,
    sauvegarder,
    titre,
)

RESUME = "eval/results/loc_pairs/loc_pairs.json"
PAIRS = "eval/sets/mined_pairs.jsonl"
STRATES = (("1", "1 fichier"), ("2-5", "2-5 fichiers"), ("\u2265 6", ">= 6 fichiers"))
COLONNES = ("Strate", "n", "Acc@1 v1", "Acc@1 v4", "Acc@5 v1", "Acc@5 v4", "MRR v1", "MRR v4")


def generer(
    out_dir,
    resume: str | Path | None = None,
    paires: str | Path | None = None,
    *,
    verifier: bool = True,
) -> tuple[Path, Path]:
    """Tableau des trois strates plus la ligne « ensemble complet ».

    ``verifier`` contrôle l'empreinte du jeu figé ; les tests sur données factices
    passent leur propre copie et désactivent la vérification.
    """
    source = resume or chemin(RESUME)
    donnees = lire_json(source)
    if verifier:
        attendu = donnees["paires"]["sha256"]
        reel = empreinte(Path(paires) if paires is not None else chemin(PAIRS))
        if reel != attendu:
            raise ValueError(
                f"empreinte de mined_pairs.jsonl différente de celle du rapport : {reel}"
            )
    strata = donnees["ventilation_n_fichiers"]
    lignes = []
    for cle, libelle in STRATES:
        bloc = strata[cle]
        lignes.append(
            [
                libelle,
                str(bloc["n"]),
                pourcentage(bloc["v1"]["acc1"]),
                pourcentage(bloc["v4"]["acc1"]),
                pourcentage(bloc["v1"]["acc5"]),
                pourcentage(bloc["v4"]["acc5"]),
                f"{bloc['v1']['rr']:.3f}",
                f"{bloc['v4']['rr']:.3f}",
            ]
        )
    n = donnees["paires"]["mesurees"]
    lignes.append(
        [
            f"Ensemble ({n})",
            str(n),
            pourcentage(donnees["variantes"]["v1"]["acc1"]),
            pourcentage(donnees["variantes"]["v4"]["acc1"]),
            pourcentage(donnees["variantes"]["v1"]["acc5"]),
            pourcentage(donnees["variantes"]["v4"]["acc5"]),
            f"{donnees['variantes']['v1']['rr']:.3f}",
            f"{donnees['variantes']['v4']['rr']:.3f}",
        ]
    )
    fig, ax = nouvelle_figure(13.5, 5.6)
    ax.set_axis_off()
    ax.grid(False)
    tableau = ax.table(cellText=lignes, colLabels=COLONNES, cellLoc="center", loc="center")
    tableau.auto_set_font_size(False)
    tableau.set_fontsize(10.5)
    tableau.scale(1, 1.8)
    for col in range(len(COLONNES)):
        cellule = tableau[0, col]
        cellule.set_facecolor("#2B5C8A")
        cellule.set_text_props(color="white", weight="bold")
        cellule = tableau[len(lignes), col]
        cellule.set_facecolor("#E8F0F8")
        cellule.set_text_props(weight="bold")
    titre(
        ax,
        "Paires minées — localisation BM25 stratifiée",
        sous_titre=(
            f"{n} paires mesurées sur {donnees['paires']['total']} · "
            f"empreinte {donnees['paires']['sha256'][:12]}…"
        ),
    )
    note(
        ax,
        "v1 = tests dans le corpus BM25 ; v4 = tests exclus. "
        "1 paire exclue (dépôt introuvable).",
    )
    return sauvegarder(fig, "fig_paires_stratifie", out_dir)
