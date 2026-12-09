"""Les huit ensembles figés : taille réelle, fenêtre et source déclarée.

Empreintes et rôles : docs/rapport/sections_methodes.md § 3.2.
Fenêtres : docs/avancement.md § 2, docs/F2_notes.md § 3, eval/localize_loc200.py § tirage,
docs/rapport/rapport.md § 2.2 (biais temporel des paires minées).
"""

from __future__ import annotations

from pathlib import Path

from commun import chemin, empreinte, note, nouvelle_figure, sauvegarder, titre

ENSEMBLES = (
    (
        "tuning.txt",
        "< 2026-03-02",
        "SWE-rebench + SWE-bench-Live",
        "8f69332b84f3c36f0fc8c9de732aa0cbe3a61fd8bd5559b4734d88a71fef5dee",
    ),
    (
        "final.txt",
        "2026-03 → 2026-05",
        "SWE-rebench-leaderboard",
        "69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4",
    ),
    (
        "compare.txt",
        "2026-01 → 2026-05",
        "SWE-rebench-leaderboard",
        "4f5b748ec7de83f73d25019d4f1f5df31bd40e8eeaf74ca9c472eddb3e43f948",
    ),
    (
        "ablation.txt",
        "2025-10-01 → 2026-03-01",
        "SWE-rebench-leaderboard",
        "5e42ac9286fbf175f1adfe7c7f28c68deb9aff0697752e80e676f0777406f9fb",
    ),
    (
        "loc200.txt",
        "< 2025-10-01",
        "Pool inventaire (rebench / Live / leaderboard)",
        "ceee797dbbc8e45562baeed4702cb216526c7a014a1e8fa9a33480fe0d3d4aba",
    ),
    (
        "synth60.txt",
        "mutants boltons (figés)",
        "boltons, mutants synthétiques",
        "bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e",
    ),
    (
        "dev_easy.txt",
        "2016-10 → 2025-02",
        "SWE-rebench (split test)",
        "034b01463c1a002afc791969dec91b76c49a9ade382b2721abe32cde69b0c293",
    ),
    (
        "mined_pairs.jsonl",
        "novembre 2026 (392/400)",
        "GitHub public, issues + PR",
        "acfaa08f187fbb5f5280394421c42fea09a5726b68a4b2e6088d4d24145f23b9",
    ),
)
COLONNES = ("Ensemble", "Taille", "Fenêtre (created_at)", "Source", "SHA-256 (12)")


def _taille(chemin_fichier: Path) -> int:
    if chemin_fichier.suffix == ".jsonl":
        return sum(1 for ligne in chemin_fichier.open(encoding="utf-8") if ligne.strip())
    return len(chemin_fichier.read_text(encoding="utf-8").split())


def generer(
    out_dir, sets_dir: str | Path | None = None, *, verifier: bool = True
) -> tuple[Path, Path]:
    """Tableau des huit ensembles ; les empreintes sont revérifiées par défaut."""
    dossier = Path(sets_dir) if sets_dir is not None else chemin("eval", "sets")
    lignes = []
    for nom, periode, source, sha in ENSEMBLES:
        fichier = dossier / nom
        taille = _taille(fichier)
        if verifier:
            reel = empreinte(fichier)
            if reel != sha:
                raise ValueError(f"{nom} : empreinte figée différente ({reel})")
        lignes.append([nom, str(taille), periode, source, sha[:12] + "…"])
    fig, ax = nouvelle_figure(14, 7.6)
    ax.set_axis_off()
    ax.grid(False)
    tableau = ax.table(cellText=lignes, colLabels=COLONNES, cellLoc="left", loc="center")
    tableau.auto_set_font_size(False)
    tableau.set_fontsize(9.8)
    tableau.scale(1, 1.65)
    for col in range(len(COLONNES)):
        cellule = tableau[0, col]
        cellule.set_facecolor("#2B5C8A")
        cellule.set_text_props(color="white", weight="bold")
        cellule.set_text_props(ha="center" if col == 1 else "left")
        for ligne in range(1, len(lignes) + 1):
            cellule = tableau[ligne, col]
            cellule.set_text_props(ha="center" if col == 1 else "left")
            if ligne % 2 == 0:
                cellule.set_facecolor("#F1F5F9")
    titre(
        ax,
        "Huit ensembles figés — taille, période, source",
        sous_titre="Graine 42 · disjoints deux à deux · empreintes vérifiées le 22/11/2026",
    )
    note(ax, "Aucun résultat de final ou d'ablation n'est lu pour construire ce tableau.")
    return sauvegarder(fig, "fig_ensembles_figes", out_dir)
