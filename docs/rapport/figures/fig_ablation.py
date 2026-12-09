"""Figure différée : ablation réduite, paires appariées uniquement.

Sources vérifiées dans ``eval/e4_report.py`` : ``eval/results/ablation30_loc_complete.json``
et ``eval/results/ablation30_loc_bm25.json`` (rapports agrégés). Décision figée
(docs/rapport/sections_methodes.md § 4) : aucun chiffre absolu issu de l'ablation n'est publié,
seules les paires discordantes et le p exact sont affichés.
"""

from __future__ import annotations

from pathlib import Path

from commun import BLEU, ORANGE, chemin, lire_json, note, nouvelle_figure, sauvegarder, titre

RAPPORTS = (
    ("complète", "ablation30_loc_complete.json", BLEU),
    ("BM25 seule", "ablation30_loc_bm25.json", ORANGE),
)


def generer(out_dir, dossier: str | Path | None = None) -> tuple[Path, Path] | None:
    """Renvoie ``None`` sans rien écrire tant que les deux rapports n'existent pas."""
    root = Path(dossier) if dossier is not None else chemin("eval", "results")
    chemins = [root / nom for _, nom, _ in RAPPORTS]
    if not all(p.is_file() for p in chemins):
        return None
    fig, ax = nouvelle_figure(11, 5.6)
    largeur = 0.34
    valeurs = []
    paires_config = zip(RAPPORTS, chemins, strict=True)
    for i, ((libelle, _, couleur), chemin_rapport) in enumerate(paires_config):
        resume = lire_json(chemin_rapport)["resume"]
        m = resume["regle_stricte"]["mcnemar"]
        valeurs.append((libelle, m["a0_seul"], m["a1_seul"], m["p_exact"], couleur))
        for decalage, cle in ((-largeur / 2, "a0_seul"), (largeur / 2, "a1_seul")):
            h = m[cle]
            barre = ax.bar(
                i + decalage, h, largeur, color=couleur, label=libelle if i == 0 else None
            )
            ax.text(
                barre[0].get_x() + barre[0].get_width() / 2,
                h + 0.3,
                str(h),
                ha="center",
                fontsize=9,
            )
        ax.text(i, max(m["a0_seul"], m["a1_seul"]) + 2, f"p = {m['p_exact']}", ha="center")
    ax.set_xticks(range(len(valeurs)), [v[0] for v in valeurs])
    ax.set_ylabel("Paires discordantes")
    ax.set_ylim(0, max(max(v[1], v[2]) for v in valeurs) * 1.4 + 3)
    ax.legend(frameon=False, title="Configuration")
    titre(
        ax,
        "Ablation réduite — comparaison appariée",
        sous_titre="30 premières tâches de ablation.txt · aucun chiffre absolu publié",
    )
    note(ax, "Source : rapports agrégés eval/results/ablation30_loc_*.json ; pas de taux absolu.")
    return sauvegarder(fig, "fig_ablation_appariee", out_dir)
