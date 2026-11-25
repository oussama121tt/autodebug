"""Utilitaires communs aux figures du rapport (matplotlib, CPU uniquement).

Toutes les figures sont produites en PNG (projection) et en SVG (rapport/édition).
Le backend Agg est forcé : aucun affichage, aucun GPU, aucun service externe.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

RACINE = Path(__file__).resolve().parents[3]
BLEU = "#2B5C8A"
ORANGE = "#D9822B"
GRIS = "#6B7280"
VERT = "#3E8E7E"
ROUGE = "#B45454"
FOND = "#F7F9FC"

PALETTE = (BLEU, ORANGE, VERT, ROUGE)


def chemin(*parts: str) -> Path:
    """Chemin absolu depuis la racine du dépôt."""
    return RACINE.joinpath(*parts)


def lire_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def empreinte(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def nouvelle_figure(largeur: float = 12.0, hauteur: float = 6.4, *, ncols: int = 1):
    """Figure propre, prête pour une diapositive 16:9 ou le rapport."""
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.titlesize": 15,
            "axes.labelsize": 11,
            "axes.edgecolor": "#CBD5E1",
            "axes.grid": True,
            "grid.color": "#E2E8F0",
            "grid.linewidth": 0.7,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )
    fig, ax = plt.subplots(figsize=(largeur, hauteur), ncols=ncols)
    return fig, ax


def sauvegarder(fig, nom: str, out_dir: str | Path) -> tuple[Path, Path]:
    """Écrit ``<nom>.png`` et ``<nom>.svg`` dans ``out_dir``."""
    dossier = Path(out_dir)
    dossier.mkdir(parents=True, exist_ok=True)
    png = dossier / f"{nom}.png"
    svg = dossier / f"{nom}.svg"
    fig.savefig(png, dpi=180, bbox_inches="tight", facecolor="white")
    fig.savefig(svg, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return png, svg


def titre(ax, texte: str, *, sous_titre: str | None = None) -> None:
    ax.set_title(texte, pad=22 if sous_titre else 12, weight="bold")
    if sous_titre:
        ax.text(
            0.5,
            1.015,
            sous_titre,
            transform=ax.transAxes,
            ha="center",
            va="bottom",
            fontsize=9.5,
            color=GRIS,
        )


def note(ax, texte: str, *, y: float = -0.16) -> None:
    ax.text(
        0.0,
        y,
        texte,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=8.5,
        color=GRIS,
    )


def pourcentage(valeur: float) -> str:
    return f"{100 * valeur:.1f} %"


def boite(
    ax,
    x: float,
    y: float,
    largeur: float,
    hauteur: float,
    texte: str,
    *,
    couleur: str = BLEU,
    fontsize: float = 10.5,
) -> None:
    """Boîte arrondie pour les schémas (coordonnees de 0 a 12 et de 0 a 7)."""
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            largeur,
            hauteur,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            linewidth=1.4,
            edgecolor=couleur,
            facecolor="white",
        )
    )
    ax.text(
        x + largeur / 2,
        y + hauteur / 2,
        texte,
        ha="center",
        va="center",
        fontsize=fontsize,
        color="#1F2937",
        linespacing=1.35,
    )


def fleche(ax, x1: float, y1: float, x2: float, y2: float, *, couleur: str = GRIS) -> None:
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops={"arrowstyle": "->", "lw": 1.5, "color": couleur, "shrinkA": 2, "shrinkB": 2},
    )


def schema(largeur: float = 12.0, hauteur: float = 6.4):
    """Axes sans graduations, limites fixes, pour les schémas."""
    fig, ax = nouvelle_figure(largeur, hauteur)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7)
    ax.set_axis_off()
    ax.grid(False)
    return fig, ax
