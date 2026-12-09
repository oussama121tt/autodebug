"""Figure différée : scoring du kit A/B d'explications.

Source vérifiée dans ``eval/explain_eval/score.py`` : ``score.json`` avec
``notes.agrege.<source>.<critere> = {n, moyenne, ic95}``, sources A1 / reference,
critères cause / emplacement / preuves / clarte, et ``preference.comptage``.
Le mapping d'anonymisation n'est jamais lu ni projeté.
"""

from __future__ import annotations

from pathlib import Path

from commun import BLEU, ORANGE, chemin, lire_json, note, nouvelle_figure, sauvegarder, titre

SCORE = "eval/results/explain/score_2annot/score.json"
CRITERES = (
    ("cause", "Cause"),
    ("emplacement", "Emplacement"),
    ("preuves", "Preuves"),
    ("clarte", "Clarté"),
)


def generer(out_dir, score: str | Path | None = None) -> tuple[Path, Path] | None:
    """Renvoie ``None`` sans rien écrire si le scoring n'existe pas encore."""
    source = Path(score) if score is not None else chemin(SCORE)
    if not source.is_file():
        return None
    donnees = lire_json(source)
    notes = donnees["notes"]["agrege"]
    fig, ax = nouvelle_figure(12.5, 6.0)
    x = list(range(len(CRITERES)))
    largeur = 0.34
    origines = ((-largeur / 2, "A1", BLEU), (largeur / 2, "reference", ORANGE))
    for decalage, origine, couleur in origines:
        moyennes, bas, haut = [], [], []
        for cle, _ in CRITERES:
            stat = notes[origine][cle]
            moyennes.append(stat["moyenne"])
            ic = stat.get("ic95") or [stat["moyenne"], stat["moyenne"]]
            bas.append(max(0.0, stat["moyenne"] - ic[0]))
            haut.append(max(0.0, ic[1] - stat["moyenne"]))
        barres = ax.bar(
            [xi + decalage for xi in x],
            moyennes,
            largeur,
            label="Agent" if origine == "A1" else "Référence",
            color=couleur,
            yerr=[bas, haut],
            capsize=5,
        )
        for barre, (cle, _) in zip(barres, CRITERES, strict=True):
            n = notes[origine][cle]["n"]
            ax.text(
                barre.get_x() + barre.get_width() / 2,
                barre.get_height() + max(haut) + 0.12,
                f"n={n}",
                ha="center",
                fontsize=8,
            )
    ax.set_xticks(x, [libelle for _, libelle in CRITERES])
    ax.set_ylim(0, 5.5)
    ax.set_ylabel("Note moyenne (IC 95 % bootstrap)")
    ax.legend(frameon=False)
    compte = donnees["preference"]["comptage"]
    titre(
        ax,
        "Explications — grille en aveugle",
        sous_titre=(
            f"{donnees['n_taches']} tâches · {donnees['n_annotations']} annotations · "
            f"préférences A1 {compte.get('A1', 0)} / référence {compte.get('reference', 0)} "
            f"/ égalité {compte.get('egalite', 0)}"
        ),
    )
    note(ax, "Mapping d'anonymisation séparé : ni lu ni projeté. IC bootstrap graine 42.")
    return sauvegarder(fig, "fig_explications_scores", out_dir)
