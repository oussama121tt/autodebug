# Figures du rapport et de la soutenance

Toutes les figures sont générées en **PNG** (projection) et **SVG** (rapport / édition)
par matplotlib avec le backend `Agg` : aucun affichage, aucun GPU, aucun Podman, aucun
llama-server, aucun réseau, aucun clone. La dépendance est déclarée dans l'extra `figures`
de `pyproject.toml` et verrouillée dans `uv.lock`.

## Commande unique

Depuis la racine du dépôt :

```powershell
python -m uv run --extra figures python docs/rapport/figures/generer_toutes.py
```

Si l'environnement virtuel est déjà synchronisé avec l'extra :

```powershell
.venv/Scripts/python.exe docs/rapport/figures/generer_toutes.py
```

La commande écrit dans ce dossier et affiche une ligne `OK` par figure produite. Les
figures dont la source n'existe pas encore sont affichées comme `IGNORÉ` : aucun fichier
n'est créé et aucun chiffre n'est inventé.

## Figures produites

### Disponibles maintenant (19)

| Figure | Contenu | Source lue |
|---|---|---|
| `fig_probleme` | issue + dépôt → agent local → diagnostic + patch | aucune (schéma) |
| `fig_contraintes` | machine / modèle / exécution / gel | aucune (schéma) |
| `fig_pipeline` | neuf étapes traçables | aucune (schéma) |
| `fig_entree` | dossier local ou URL → dossier git minimal → `run_case` | aucune (schéma) |
| `fig_index` | fichiers → symboles → tokens → BM25 + graphe | aucune (schéma) |
| `fig_repro` | test unique → exécution isolée → juge v2 | aucune (schéma) |
| `fig_explication` | fiches anonymisées → grille | aucune (schéma) |
| `fig_protocole` | contrôle → exclusions → A1/A0 → statistiques | aucune (schéma) |
| `fig_t3_schema` | données licenciées → prompt → LoRA → mesure → règle | aucune (schéma) |
| `fig_limites` | menace / impact / mitigation | aucune (schéma) |
| `fig_localisation_loc200` | Acc@1, Acc@5, MRR, v1 vs v4, IC bootstrap | `eval/results/localize_bm25_loc200_resume.json` |
| `fig_paires_stratifie` | tableau stratifié 1 / 2-5 / ≥ 6 fichiers | `eval/results/loc_pairs/loc_pairs.json` + empreinte de `eval/sets/mined_pairs.jsonl` |
| `fig_t3_sources` | 2 796 train / 204 val, deux sources licenciées | `data/ft/t3_train.jsonl`, `data/ft/t3_val.jsonl` |
| `fig_t3_longueurs` | boîtes des tokens prompt / sortie | les deux mêmes JSONL |
| `fig_t3_depots` | 193 dépôts, zéro chevauchement train/val | les deux JSONL + `data/ft/t3_stats.json` |
| `fig_ensembles_figes` | huit ensembles : taille, période, source, SHA | `eval/sets/*`, métadonnées de `docs/rapport/sections_methodes.md` |
| `fig_resultats_final` | A0 contre A1, règles stricte et ajustée, McNemar | `eval/results/final.json` (rapport agrégé uniquement) |
| `fig_t3_resultats` | 2B base / 2B + LoRA / 9B, IC Wilson, McNemar | `eval/results/t3/t3_stats.json` |
| `fig_explications_scores` | notes par critère A1 / référence, préférences (deux annotateurs LLM, 42 annotations) | `eval/results/explain/score_2annot/score.json` |

### Différée (1) — absente tant que l'ablation n'est pas mesurée

| Figure | Source attendue | Règle |
|---|---|---|
| `fig_ablation_appariee` | `eval/results/ablation30_loc_complete.json` et `ablation30_loc_bm25.json` | paires discordantes et `p` seulement, aucun taux absolu |

Cette figure reste absente : l'ablation a été arrêtée le 26/11 avec **0 tâche terminée** et aucun
fichier agrégé n'existe. Le script teste seulement la présence des fichiers et n'invente aucun
chiffre.

## Mapping des 21 diapositives

| Diapo | Titre court | Figure à projeter | État |
|---:|---|---|---|
| 1 | Titre | aucun fichier : bandeau texte `autodebug`, 100 % local | à composer dans le deck |
| 2 | Problème et question de recherche | `fig_probleme.png` / `.svg` | disponible |
| 3 | Cahier des charges | `fig_contraintes.png` / `.svg` | disponible |
| 4 | Architecture globale | `fig_pipeline.png` / `.svg` | disponible |
| 5 | Entrée et ingestion | `fig_entree.png` / `.svg` | disponible |
| 6 | Indexation du dépôt | `fig_index.png` / `.svg` | disponible |
| 7 | Reproduction | `fig_repro.png` / `.svg` | disponible |
| 8 | Localisation | `fig_paires_stratifie.png` ; `fig_localisation_loc200.png` en annexe | disponible |
| 9 | Pré-traitement et embeddings | tableau texte du rapport § 5.7 (`eval/results/nlp_complement/tableaux.md`) | texte disponible |
| 10 | Explication de la cause | `fig_explication.png` ; `fig_explications_scores` | disponible |
| 11 | Patch, validation, rapport | capture `docs/ui/rapport-clair.png` (hors script) | capture à vérifier |
| 12 | Données et ensembles figés | `fig_ensembles_figes.png` / `.svg` | disponible |
| 13 | Protocole d'évaluation | `fig_protocole.png` / `.svg` | disponible |
| 14 | Résultats du final | tableau texte recopié de `docs/rapport/sections_resultats.md` ; `fig_resultats_final` | disponible ; ablation sans figure |
| 15 | Bugs contrôlés contre bugs réels | tableau texte du rapport § 5.3.1 (`eval/results/toybugs_final/`) | texte disponible |
| 16 | Diagnostic exploratoire | entonnoir et tableau court de `docs/diagnostic_final.md` ; aucune figure générée | texte disponible |
| 17 | Fine-tuning T3' | `fig_t3_schema.png` ; `fig_t3_sources`, `fig_t3_longueurs`, `fig_t3_depots`, `fig_t3_resultats` | disponible |
| 18 | Démonstration | captures `docs/ui/analyse-direct-clair.png` et `docs/ui/rapport-clair.png` | hors script |
| 19 | Limites et menaces | `fig_limites.png` / `.svg` | disponible |
| 20 | Correspondance avec le cours | tableau texte du rapport § 1.1 | texte disponible |
| 21 | Travaux futurs et synthèse | texte : fil rouge (rapport § 10.0) | à composer dans le deck |

Règle de forme reprise de `docs/rapport/diapos_brouillon.md` : une idée par diapositive,
au plus une figure principale, 3 à 5 points affichés. Les résultats du final sont projetés
sous forme de tableau texte (diapositive 14) et avec `fig_resultats_final` ; le diagnostic
exploratoire reste un tableau court (diapositive 16), sans figure. Aucun checkpoint n'est lu :
`fig_resultats_final` ne lit que le rapport agrégé. Seule l'ablation reste sans figure : elle a
été arrêtée avec **0 tâche terminée** et aucun fichier agrégé n'existe. Les 19 autres figures
sont disponibles.

## Tests

```powershell
.venv/Scripts/python.exe -m pytest tests/test_figures.py -q
```

Les neuf tests écrivent des données **factices** dans des répertoires `tmp_path`, y
produisent les PNG/SVG, puis pytest les supprime. Aucun test ne lit un résultat réel de
`final`, d'ablation, T3' ou du kit d'explications.
