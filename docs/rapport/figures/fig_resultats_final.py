"""Figure différée : résultats agrégés du jeu `final` (jamais ouverte tant qu'elle n'existe pas).

Source vérifiée dans ``eval/e4_report.py`` : ``eval/results/final.json``, clé ``resume``,
avec ``regle_stricte`` / ``regle_ajustee`` dont les champs ``resolu_a0`` et ``resolu_a1``
sont des chaînes ``k/n = xx % [Wilson 95 % : lo ; hi %]`` et ``mcnemar``.
Aucun checkpoint par tâche n'est consulté.
"""

from __future__ import annotations

import re
from pathlib import Path

from commun import BLEU, ORANGE, chemin, lire_json, note, nouvelle_figure, sauvegarder, titre

RAPPORT = "eval/results/final.json"
REGLES = (("regle_stricte", "Stricte"), ("regle_ajustee", "Ajustée"))
TAUX_RE = re.compile(r"(?P<k>\d+)/(?P<n>\d+)")
WILSON_RE = re.compile(r"Wilson 95 % :\s*(?P<lo>[\d.]+)\s*;\s*(?P<hi>[\d.]+)")


def _taux(texte: str) -> tuple[float, float, float]:
    taux = TAUX_RE.search(texte or "")
    wilson = WILSON_RE.search(texte or "")
    if not taux:
        return 0.0, 0.0, 0.0
    k, n = int(taux["k"]), int(taux["n"])
    if not n:
        return 0.0, 0.0, 0.0
    if wilson:
        return k / n, float(wilson["lo"]) / 100, float(wilson["hi"]) / 100
    return k / n, k / n, k / n


def generer(out_dir, rapport: str | Path | None = None) -> tuple[Path, Path] | None:
    """Renvoie ``None`` sans rien écrire si le rapport agrégé n'existe pas encore."""
    source = Path(rapport) if rapport is not None else chemin(RAPPORT)
    if not source.is_file():
        return None
    resume = lire_json(source)["resume"]
    fig, axes = nouvelle_figure(12.5, 6.0, ncols=2)
    ax = axes[0]
    x = list(range(len(REGLES)))
    largeur = 0.34
    for decalage, cle, couleur in ((-largeur / 2, "A0", BLEU), (largeur / 2, "A1", ORANGE)):
        valeurs, bas, haut = [], [], []
        for regle, _ in REGLES:
            v, lo, hi = _taux(resume[regle][f"resolu_{cle.lower()}"])
            valeurs.append(v)
            bas.append(max(0.0, v - lo))
            haut.append(max(0.0, hi - v))
        barres = ax.bar(
            [xi + decalage for xi in x],
            valeurs,
            largeur,
            label=cle,
            color=couleur,
            yerr=[bas, haut],
            capsize=5,
        )
        for barre, regle in zip(barres, REGLES, strict=True):
            texte = resume[regle[0]][f"resolu_{cle.lower()}"]
            court = TAUX_RE.search(texte)
            ax.text(
                barre.get_x() + barre.get_width() / 2,
                min(0.98, barre.get_height() + 0.06),
                court.group(0) if court else "—",
                ha="center",
                fontsize=9,
            )
    ax.set_xticks(x, [libelle for _, libelle in REGLES])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Taux résolu (IC Wilson 95 %)")
    ax.legend(frameon=False)
    ax.set_title("A0 contre A1", fontsize=11)

    ax = axes[1]
    paires = []
    for regle, libelle in REGLES:
        m = resume[regle]["mcnemar"]
        paires.append((libelle, m["a0_seul"], m["a1_seul"], m["p_exact"]))
    largeur = 0.34
    ax.bar([0 - largeur / 2], [paires[0][1]], largeur, label="A0 seul", color=BLEU)
    ax.bar([0 + largeur / 2], [paires[0][2]], largeur, label="A1 seul", color=ORANGE)
    ax.bar([1 - largeur / 2], [paires[1][1]], largeur, color=BLEU)
    ax.bar([1 + largeur / 2], [paires[1][2]], largeur, color=ORANGE)
    for position, (_, a0, a1, p) in zip((0, 1), paires, strict=True):
        ax.text(position, max(a0, a1) + 1, f"p = {p}", ha="center", fontsize=9)
    ax.set_xticks([0, 1], [libelle for libelle, _, _, _ in paires])
    ax.set_ylabel("Paires discordantes")
    ax.legend(frameon=False)
    ax.set_title("McNemar bilatéral", fontsize=11)
    titre(
        ax,
        "Résultat final — jeu de 80 tâches",
        sous_titre="Sources : eval/results/final.json (rapport agrégé uniquement)",
    )
    note(axes[1], "Une tâche non lancée reste « non mesurée », jamais un échec.", y=-0.2)
    return sauvegarder(fig, "fig_resultats_final", out_dir)
