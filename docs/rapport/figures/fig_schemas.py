"""Schémas sans données : un seul par idée, conformément au brouillon de soutenance."""

from __future__ import annotations

from collections.abc import Callable

from commun import BLEU, GRIS, ORANGE, VERT, boite, fleche, sauvegarder, schema, titre

NOMS: list[tuple[str, str, Callable[[], object]]] = []


def _enregistrer(nom: str, diapo: str, fonction: Callable[[], object]) -> None:
    NOMS.append((nom, diapo, fonction))


def _probleme():
    fig, ax = schema(12, 4.8)
    titre(ax, "Du bug signalé au patch vérifiable")
    boite(ax, 0.4, 2.3, 3.0, 1.5, "Issue + dépôt\nsources locales")
    boite(ax, 4.5, 2.3, 3.0, 1.5, "Agent local\nreproduire → expliquer", couleur=ORANGE)
    boite(ax, 8.6, 2.3, 3.0, 1.5, "Diagnostic + patch\ntesté, lisible", couleur=VERT)
    fleche(ax, 3.4, 3.05, 4.5, 3.05)
    fleche(ax, 7.5, 3.05, 8.6, 3.05)
    ax.text(6, 0.9, "Sans cloud : le code ne quitte pas le poste.", ha="center", color=GRIS)
    return fig


def _contraintes():
    fig, ax = schema(12, 6.0)
    titre(ax, "Quatre contraintes, un seul poste")
    bandes = [
        (5.15, "Machine", "i7-13650HX · 16 Go · RTX 5050 8 Go\nWindows 11 natif, pas de WSL", BLEU),
        (3.65, "Modèle", "llama.cpp · Qwen3.5-9B Q4_K_M\n127.0.0.1:8080", ORANGE),
        (2.15, "Exécution", "Podman rootful · réseau coupé\nmem_limit · git apply / reset", VERT),
        (0.65, "Gel", "tag gel-agent · prompts empreintés\ndocs/gel_agent.json", GRIS),
    ]
    for y, nom, texte, couleur in bandes:
        boite(ax, 0.5, y, 2.0, 1.1, nom, couleur=couleur)
        boite(ax, 2.8, y, 8.7, 1.1, texte, couleur=couleur, fontsize=10)
    return fig


def _pipeline():
    fig, ax = schema(12, 5.6)
    titre(ax, "Pipeline gelé : neuf étapes traçables")
    etapes = [
        "ingest",
        "index",
        "reproduce",
        "localize",
        "explain",
        "patches",
        "validate",
        "select",
        "report",
    ]
    largeur, ecart = 1.18, 0.16
    x0 = 0.25
    for i, nom in enumerate(etapes):
        x = x0 + i * (largeur + ecart)
        boite(ax, x, 2.7, largeur, 1.1, nom, couleur=BLEU if i < 4 else VERT, fontsize=9)
        if i:
            fleche(ax, x - ecart, 3.25, x, 3.25)
    boite(ax, 2.2, 0.75, 3.0, 0.95, "dossier local / URL GitHub", couleur=ORANGE, fontsize=9.5)
    fleche(ax, 3.7, 1.7, 3.7, 2.7, couleur=ORANGE)
    ax.text(
        9.3,
        1.2,
        "Événements à chaque étape\n→ échec attribuable au nœud",
        ha="center",
        color=GRIS,
        fontsize=9,
    )
    return fig


def _entree():
    fig, ax = schema(12, 5.4)
    titre(ax, "Une seule source, un même dossier local")
    boite(ax, 0.3, 4.6, 3.2, 1.0, "Dossier local existant", couleur=BLEU)
    boite(ax, 0.3, 2.8, 3.2, 1.0, "URL GitHub publique", couleur=BLEU)
    boite(
        ax,
        4.4,
        4.6,
        3.5,
        1.0,
        "Sans .git → copie\ndans data/inputs/<nom>/",
        couleur=ORANGE,
        fontsize=9,
    )
    boite(
        ax,
        4.4,
        2.8,
        3.5,
        1.0,
        "Clone --depth 1\npuis .git neuf",
        couleur=ORANGE,
        fontsize=9,
    )
    boite(
        ax,
        8.7,
        3.65,
        3.0,
        1.3,
        "run_case(repo=…)\nVue agent sans patch",
        couleur=VERT,
        fontsize=9.5,
    )
    fleche(ax, 3.5, 5.1, 4.4, 5.1)
    fleche(ax, 3.5, 3.3, 4.4, 3.3)
    fleche(ax, 7.9, 5.1, 8.7, 4.3)
    fleche(ax, 7.9, 3.3, 8.7, 3.9)
    ax.text(
        6,
        1.1,
        "Le dossier utilisateur n'est jamais modifié (contenu ni .git).",
        ha="center",
        color=GRIS,
    )
    return fig


def _index():
    fig, ax = schema(12, 5.2)
    titre(ax, "Indexation : symboles, tokens, deux outils")
    boite(ax, 0.3, 2.8, 2.4, 1.1, "Fichiers .py", couleur=BLEU)
    boite(ax, 3.1, 2.8, 2.4, 1.1, "Symboles\ntree-sitter", couleur=BLEU, fontsize=9.5)
    boite(ax, 5.9, 2.8, 2.4, 1.1, "Tokens\nsnake/Camel", couleur=BLEU, fontsize=9.5)
    boite(ax, 8.7, 4.3, 2.9, 1.0, "BM25s", couleur=ORANGE)
    boite(ax, 8.7, 2.0, 2.9, 1.0, "Graphe d'appels", couleur=ORANGE)
    boite(ax, 5.9, 0.6, 5.7, 0.8, "Cache clé par SHA-256 du contenu", couleur=GRIS, fontsize=9)
    for x1 in (2.7, 5.5, 8.3):
        fleche(ax, x1, 3.35, x1 + 0.4, 3.35)
    fleche(ax, 8.3, 3.35, 8.7, 4.7)
    fleche(ax, 8.3, 3.0, 8.7, 2.5)
    return fig


def _repro():
    fig, ax = schema(12, 5.0)
    titre(ax, "Reproduction : un test, trois portes")
    etapes = [
        (0.3, "Issue + dépôt", BLEU),
        (3.2, "Un test pytest\nformat strict", BLEU),
        (6.1, "Exécution isolée\nsandbox / Podman", ORANGE),
        (9.0, "Juge v2 + cohérence\ntest retenu", VERT),
    ]
    for x, texte, couleur in etapes:
        boite(ax, x, 2.7, 2.5, 1.3, texte, couleur=couleur, fontsize=9.5)
    for x in (2.8, 5.7, 8.6):
        fleche(ax, x, 3.35, x + 0.4, 3.35)
    ax.text(6, 1.1, "Sans test validé, la suite n'est qu'une hypothèse.", ha="center", color=GRIS)
    return fig


def _protocole():
    fig, ax = schema(12, 5.4)
    titre(ax, "Protocole pré-enregistré : lire avant de conclure")
    etapes = [
        (0.3, "Environnement\nsous contrôle", BLEU),
        (3.2, "Exclusions\nécrites", BLEU),
        (6.1, "A1 gelé\ncontre A0", ORANGE),
        (9.0, "Strict / ajusté\npuis statistiques", VERT),
    ]
    for x, texte, couleur in etapes:
        boite(ax, x, 2.8, 2.5, 1.3, texte, couleur=couleur, fontsize=9.5)
    for x in (2.8, 5.7, 8.6):
        fleche(ax, x, 3.45, x + 0.4, 3.45)
    ax.text(
        6,
        1.1,
        "Wilson 95 % · McNemar bilatéral · non lancé ≠ échec · sous-groupes < 10 descriptifs",
        ha="center",
        color=GRIS,
        fontsize=9,
    )
    return fig


def _explication():
    fig, ax = schema(12, 5.2)
    titre(ax, "Explications : comparaison en aveugle")
    boite(ax, 0.4, 4.4, 3.0, 1.0, "Fiche de l'agent", couleur=BLEU)
    boite(ax, 0.4, 2.5, 3.0, 1.0, "Fiche référence", couleur=BLEU)
    boite(
        ax,
        4.2,
        3.3,
        3.3,
        1.3,
        "Anonymisation\ngraine 42, mapping séparé",
        couleur=ORANGE,
        fontsize=9.5,
    )
    boite(
        ax,
        8.3,
        3.3,
        3.2,
        1.3,
        "Grille 4 critères\n+ préférence globale",
        couleur=VERT,
        fontsize=9.5,
    )
    fleche(ax, 3.4, 4.8, 4.2, 4.0)
    fleche(ax, 3.4, 2.9, 4.2, 3.8)
    fleche(ax, 7.5, 3.95, 8.3, 3.95)
    ax.text(6, 1.2, "Aucune étiquette d'origine visible par l'annotateur.", ha="center", color=GRIS)
    return fig


def _t3():
    fig, ax = schema(12, 5.2)
    titre(ax, "T3' : spécialiser la reproduction, rien d'autre")
    boite(
        ax,
        0.3,
        2.8,
        2.6,
        1.2,
        "Données licenciées\nSWE-smith + rebench",
        couleur=BLEU,
        fontsize=9,
    )
    boite(ax, 3.3, 2.8, 2.6, 1.2, "Prompt gelé\nreproduce.md", couleur=BLEU, fontsize=9)
    boite(ax, 6.3, 2.8, 2.6, 1.2, "LoRA 2B\nr=16, alpha=32", couleur=ORANGE, fontsize=9)
    boite(
        ax,
        9.3,
        2.8,
        2.4,
        1.2,
        "Évaluation\nreproduction seule",
        couleur=VERT,
        fontsize=9,
    )
    for x in (2.9, 5.9, 8.9):
        fleche(ax, x, 3.4, x + 0.4, 3.4)
    ax.text(
        6,
        1.1,
        "Succès = taux supérieur ET McNemar p < 0,05 (règle écrite avant mesure).",
        ha="center",
        color=GRIS,
        fontsize=9,
    )
    return fig


def _limites():
    fig, ax = schema(12, 5.0)
    titre(ax, "Menaces à la validité : annoncées, pas masquées")
    colonnes = [
        (0.4, "Menace", BLEU),
        (4.4, "Impact", ORANGE),
        (8.4, "Mitigation", VERT),
    ]
    for x, nom, couleur in colonnes:
        boite(ax, x, 4.9, 3.2, 0.8, nom, couleur=couleur)
    lignes = [
        ("Ablation arrêtée (0 tâche)", "Effet non mesuré", "A1 / BM25 sur 79 tâches"),
        ("Biais temporel pairs", "Generalisation", "392/400 signalés"),
        ("Environnements invalides", "Dénominateur", "Exclus et documentés"),
        ("Étiquettes à une passe", "Accord non mesuré", "A/B en aveugle"),
    ]
    for i, (a, b, c) in enumerate(lignes):
        y = 3.65 - i * 0.95
        for (x, _, couleur), texte in zip(colonnes, (a, b, c), strict=True):
            boite(ax, x, y, 3.2, 0.78, texte, couleur=couleur, fontsize=9)
    return fig


_enregistrer("fig_probleme", "diapositive 2", _probleme)
_enregistrer("fig_contraintes", "diapositive 3", _contraintes)
_enregistrer("fig_pipeline", "diapositive 4", _pipeline)
_enregistrer("fig_entree", "diapositive 5", _entree)
_enregistrer("fig_index", "diapositive 6", _index)
_enregistrer("fig_repro", "diapositive 7", _repro)
_enregistrer("fig_explication", "diapositive 9", _explication)
_enregistrer("fig_protocole", "diapositive 12", _protocole)
_enregistrer("fig_t3_schema", "diapositive 14", _t3)
_enregistrer("fig_limites", "diapositive 16", _limites)


def generer(out_dir) -> list[str]:
    """Génère les dix schémas ; renvoie les noms de fichiers produits."""
    noms: list[str] = []
    for nom, _, fonction in NOMS:
        png, _ = sauvegarder(fonction(), nom, out_dir)
        noms.append(png.name)
    return noms
