"""Localisation BM25 sur loc200 : v1 contre v4, avec intervalles de confiance."""

from __future__ import annotations

from pathlib import Path

from commun import (
    BLEU,
    ORANGE,
    chemin,
    lire_json,
    note,
    nouvelle_figure,
    pourcentage,
    sauvegarder,
    titre,
)

RESUME = "eval/results/localize_bm25_loc200_resume.json"
METRIQUES = (("acc1", "Acc@1"), ("acc5", "Acc@5"), ("mrr", "MRR"))


def charger(resume: str | Path):
    donnees = lire_json(resume)
    # Les deux blocs sont identiques dans le fichier figé ; on privilégie « sans_les_exclues ».
    bloc = donnees.get("sans_les_exclues")
    if bloc is None:
        bloc = donnees["avec_les_exclues_ayant_des_chiffres"]
    return donnees, bloc


def generer(out_dir, resume: str | Path | None = None) -> tuple[Path, Path]:
    donnees, bloc = charger(resume or chemin(RESUME))
    fig, ax = nouvelle_figure(11.5, 6.2)
    labels = [label for _, label in METRIQUES]
    x = list(range(len(labels)))
    largeur = 0.34

    for decalage, variante, couleur in ((-largeur / 2, "v1", BLEU), (largeur / 2, "v4", ORANGE)):
        valeurs = []
        err_inf = []
        err_sup = []
        for cle, _ in METRIQUES:
            stat = bloc[f"{variante}_{cle}"]
            valeurs.append(stat["valeur"])
            bas, haut = stat["ic95"]
            err_inf.append(stat["valeur"] - bas)
            err_sup.append(haut - stat["valeur"])
        barres = ax.bar(
            [xi + decalage for xi in x],
            valeurs,
            largeur,
            label=f"{variante} — {'tests inclus' if variante == 'v1' else 'tests exclus'}",
            color=couleur,
            yerr=[err_inf, err_sup],
            capsize=5,
            error_kw={"ecolor": "#475569", "elinewidth": 1.1},
        )
        for barre, valeur in zip(barres, valeurs, strict=True):
            ax.text(
                barre.get_x() + barre.get_width() / 2,
                valeur + 0.055,
                pourcentage(valeur) if valeur < 1 else f"{valeur:.3f}",
                ha="center",
                va="bottom",
                fontsize=9,
            )
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 0.95)
    ax.set_ylabel("Score")
    ax.set_yticks([i / 10 for i in range(11)])
    ax.set_yticklabels([pourcentage(i / 10) for i in range(11)])
    ax.legend(loc="lower right", frameon=False)
    titre(
        ax,
        "Localisation BM25 sur loc200 — v1 contre v4",
        sous_titre=(
            f"n = {bloc['n']} tâches · 1 exclue pour taille · "
            f"IC 95 % bootstrap · empreinte {donnees['ensemble_sha256'][:12]}…"
        ),
    )
    mcnemar = bloc["mcnemar_acc5"]
    note(
        ax,
        "Acc@5 : McNemar exact bilatéral — v1 seul = "
        f"{mcnemar['v1_seul']}, v4 seul = {mcnemar['v4_seul']}, "
        f"p = {mcnemar['p_bilateral']} (non significatif).",
    )
    return sauvegarder(fig, "fig_localisation_loc200", out_dir)
