"""Figure différée : résultats de l'évaluation reproduction seule (T3').

Source vérifiée dans ``eval/t3_stats.py`` : ``eval/results/t3/t3_stats.json`` (copie de
``data/t3_eval/t3_stats.json``) avec
``modeles.<modele> = {n, reussites, taux, ic95_wilson}`` et
``mcnemar_2b_vs_2b_lora = {paires_appariees, discordantes, base_ok_lora_echec,
base_echec_lora_ok, p_exact_bilateral}``. Les JSONL par tâche ne sont pas lus.
"""

from __future__ import annotations

from pathlib import Path

from commun import BLEU, ORANGE, VERT, chemin, lire_json, note, nouvelle_figure, sauvegarder, titre

STATS = "eval/results/t3/t3_stats.json"
MODELES = (("2b", "2B base", BLEU), ("2b-lora", "2B + LoRA", ORANGE), ("9b", "9B (réf.)", VERT))


def generer(out_dir, stats: str | Path | None = None) -> tuple[Path, Path] | None:
    """Renvoie ``None`` sans rien écrire si l'agrégat T3' n'existe pas encore."""
    source = Path(stats) if stats is not None else chemin(STATS)
    if not source.is_file():
        return None
    donnees = lire_json(source)
    fig, axes = nouvelle_figure(12.5, 6.0, ncols=2)
    ax = axes[0]
    presents = [
        (cle, libelle, couleur) for cle, libelle, couleur in MODELES if cle in donnees["modeles"]
    ]
    couleurs, taux, bas, haut, entrees = [], [], [], [], []
    for cle, _, couleur in presents:
        entree = donnees["modeles"][cle]
        entrees.append(entree)
        couleurs.append(couleur)
        t = entree["taux"]
        taux.append(t)
        ic = entree.get("ic95_wilson")
        bas.append(t - ic[0] if ic else 0.0)
        haut.append(ic[1] - t if ic else 0.0)
    barres = ax.bar(
        [libelle for _, libelle, _ in presents],
        taux,
        color=couleurs,
        yerr=[bas, haut],
        capsize=5,
    )
    for barre, entree in zip(barres, entrees, strict=True):
        ax.text(
            barre.get_x() + barre.get_width() / 2,
            min(0.98, entree["taux"] + 0.04),
            f"{entree['reussites']}/{entree['n']}",
            ha="center",
            fontsize=9,
        )
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Taux de reproduction (IC Wilson 95 %)")
    ax.set_title("Reproduction seule", fontsize=11)

    ax = axes[1]
    m = donnees["mcnemar_2b_vs_2b_lora"]
    valeurs = [m["base_ok_lora_echec"], m["base_echec_lora_ok"]]
    ax.bar(["Base seule", "LoRA seul"], valeurs, color=[BLEU, ORANGE], width=0.5)
    for i, valeur in enumerate(valeurs):
        ax.text(i, valeur + 0.4, str(valeur), ha="center")
    ax.text(
        0.5,
        max(valeurs) * 1.25 + 1,
        f"p = {m['p_exact_bilateral']} · {m['paires_appariees']} paires",
        ha="center",
        fontsize=9,
    )
    ax.set_ylim(0, max(valeurs) * 1.5 + 3)
    ax.set_ylabel("Paires discordantes")
    ax.set_title("McNemar 2B contre 2B + LoRA", fontsize=11)
    titre(
        ax,
        "T3' — reproduction seule (39 tâches au plus)",
        sous_titre="Source : eval/results/t3/t3_stats.json (aucun résultat de final lu)",
    )
    note(axes[0], "9B : référence descriptive, exclu de la règle de succès.", y=-0.2)
    note(
        axes[1],
        "Succès = taux supérieur ET p < 0,05 ; sinon « pas d'amélioration démontrée ».",
        y=-0.2,
    )
    return sauvegarder(fig, "fig_t3_resultats", out_dir)
