"""T3' — statistiques des données déjà construites (sources, longueurs, dépôts)."""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from commun import (
    BLEU,
    ORANGE,
    chemin,
    note,
    nouvelle_figure,
    sauvegarder,
    titre,
)

TRAIN = "data/ft/t3_train.jsonl"
VAL = "data/ft/t3_val.jsonl"
STATS = "data/ft/t3_stats.json"
SOURCES = (("swe_smith_py", "SWE-smith-py (MIT)"), ("swe_rebench", "SWE-rebench test (CC BY 4.0)"))
SPLITS = (("train", "Entraînement", BLEU), ("val", "Validation", ORANGE))


def collecter(train: str | Path, val: str | Path) -> dict[str, dict[str, Any]]:
    """Lit les deux JSONL en flux : ni patch, ni résultat de `final` n'est consulté."""
    resultat: dict[str, dict[str, Any]] = {}
    for nom, chemin_fichier in (("train", train), ("val", val)):
        sources: Counter[str] = Counter()
        repos: set[str] = set()
        prompts: list[int] = []
        completions: list[int] = []
        with Path(chemin_fichier).open(encoding="utf-8") as flux:
            for ligne in flux:
                if not ligne.strip():
                    continue
                entree = json.loads(ligne)
                sources[entree["source"]] += 1
                repos.add(entree["repo"])
                prompts.append(entree["n_prompt_tokens"])
                completions.append(entree["n_completion_tokens"])
        resultat[nom] = {
            "sources": sources,
            "repos": repos,
            "prompts": prompts,
            "completions": completions,
        }
    return resultat


def generer_sources(out_dir, donnees: dict[str, dict[str, Any]]) -> tuple[Path, Path]:
    fig, ax = nouvelle_figure(11, 5.4)
    noms = [label for _, label in SOURCES]
    y = list(range(len(noms)))
    largeur = 0.34
    for decalage, (cle, _, couleur) in zip(
        (-largeur / 2, largeur / 2), SPLITS, strict=True
    ):
        valeurs = [donnees[cle]["sources"][source] for source, _ in SOURCES]
        barres = ax.barh([yi + decalage for yi in y], valeurs, largeur, label=cle, color=couleur)
        for barre, valeur in zip(barres, valeurs, strict=True):
            ax.text(barre.get_width() + 25, barre.get_y() + largeur / 2, f"{valeur}", va="center")
    ax.set_yticks(y, noms)
    ax.invert_yaxis()
    ax.set_xlabel("Nombre d'exemples")
    ax.legend(frameon=False, loc="lower right")
    titre(
        ax,
        "T3' — sources des 3 000 exemples",
        sous_titre="2 796 entraînement · 204 validation · prompts du nœud reproduce gelé",
    )
    note(ax, "Licences vérifiées via l'API Hugging Face et consignées dans docs/F2_notes.md, § 7.")
    return sauvegarder(fig, "fig_t3_sources", out_dir)


def generer_longueurs(out_dir, donnees: dict[str, dict[str, Any]]) -> tuple[Path, Path]:
    fig, axes = nouvelle_figure(12, 5.6, ncols=2)
    panneaux = (
        (axes[0], "prompts", "Tokens du prompt", "seuil : 6 000 tokens"),
        (axes[1], "completions", "Tokens de la sortie", "test pytest unique, 5 à 60 lignes"),
    )
    for ax, cle, label, precision in panneaux:
        cle_donnees = "prompts" if cle == "prompts" else "completions"
        séries = [donnees[split][cle_donnees] for split, _, _ in SPLITS]
        boites = ax.boxplot(
            séries,
            tick_labels=["Train", "Validation"],
            patch_artist=True,
            widths=0.5,
            showfliers=False,
        )
        for boite, (_, _, couleur) in zip(boites["boxes"], SPLITS, strict=True):
            boite.set_facecolor(couleur)
            boite.set_alpha(0.8)
        ax.set_ylabel(label)
        ax.set_title(f"{label} — {precision}", fontsize=11)
        ax.grid(axis="x", visible=False)
        for position, série in enumerate(séries, start=1):
            ax.text(
                position,
                max(série) + 0.02 * max(série),
                f"méd. {statistics.median(série):.0f} · max {max(série)}",
                ha="center",
                fontsize=8.5,
                color="#475569",
            )
    titre(ax, "T3' — longueurs des entrées et sorties")
    note(axes[1], "Tokenizer Qwen3.5-2B ; la perte est calculée sur la sortie seulement.", y=-0.2)
    return sauvegarder(fig, "fig_t3_longueurs", out_dir)


def generer_depots(
    out_dir, donnees: dict[str, dict[str, Any]], stats: dict | None = None
) -> tuple[Path, Path]:
    fig, ax = nouvelle_figure(11, 5.2)
    valeurs = [len(donnees[cle]["repos"]) for cle, _, _ in SPLITS]
    barres = ax.bar(["Entraînement", "Validation"], valeurs, color=[BLEU, ORANGE], width=0.55)
    for barre, valeur in zip(barres, valeurs, strict=True):
        ax.text(
            barre.get_x() + barre.get_width() / 2,
            valeur + 4,
            f"{valeur}",
            ha="center",
            weight="bold",
        )
    communs = set(donnees["train"]["repos"]) & set(donnees["val"]["repos"])
    ax.set_ylim(0, max(valeurs) * 1.2)
    ax.set_ylabel("Dépôts distincts")
    titre(
        ax,
        "T3' — dépôts répartis sans chevauchement",
        sous_titre=f"193 dépôts au total · {len(communs)} dépôt commun train/validation",
    )
    if stats:
        cibles = stats.get("cibles", {})
        note(
            ax,
            f"{cibles.get('uniques', '?')} fonctions de test cibles distinctes ; "
            f"au plus {cibles.get('max_occurrences', '?')} occurrences par cible.",
        )
    return sauvegarder(fig, "fig_t3_depots", out_dir)


def generer(out_dir, train=None, val=None, stats=None, stats_path=None) -> list[str]:
    donnees = collecter(train or chemin(TRAIN), val or chemin(VAL))
    source_stats = Path(stats_path) if stats_path is not None else chemin(STATS)
    if stats is None and source_stats.is_file():
        stats = json.loads(source_stats.read_text(encoding="utf-8"))
    noms: list[str] = []
    for fonction in (generer_sources, generer_longueurs):
        noms.append(fonction(out_dir, donnees)[0].name)
    noms.append(generer_depots(out_dir, donnees, stats)[0].name)
    return noms
