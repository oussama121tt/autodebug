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

### Disponibles maintenant (16)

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

### Différées (4) — absentes tant que les passes ne sont pas terminées

| Figure | Source attendue | Règle |
|---|---|---|
| `fig_resultats_final` | `eval/results/final.json` (rapport agrégé) | aucun checkpoint `eval/results/final/<id>.json` n'est lu |
| `fig_ablation_appariee` | `eval/results/ablation30_loc_complete.json` et `ablation30_loc_bm25.json` | paires discordantes et `p` seulement, aucun taux absolu |
| `fig_t3_resultats` | `data/t3_eval/t3_stats.json` | les JSONL par tâche ne sont pas lus |
| `fig_explications_scores` | `data/explain_eval_test/scoring/score.json` | le mapping d'anonymisation n'est jamais lu ni projeté |

Ces quatre figures restent `[À COMPLÉTER]` dans le rapport et les diapositives tant que
les fichiers ci-dessus n'existent pas. Le script ne consulte ni `eval/results/final/*.json`,
ni les rapports d'ablation réels avant leur publication : il teste seulement leur présence.

## Mapping des 18 diapositives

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
| 9 | Explication de la cause | `fig_explication.png` ; `fig_explications_scores` après scoring | schéma disponible, scoring différé |
| 10 | Patch, validation, rapport | capture `docs/ui/rapport-clair.png` (hors script) | capture à vérifier |
| 11 | Données et ensembles figés | `fig_ensembles_figes.png` / `.svg` | disponible |
| 12 | Protocole d'évaluation | `fig_protocole.png` / `.svg` | disponible |
| 13 | Résultats du final | tableau texte recopié de `docs/rapport/sections_resultats.md` ; `fig_resultats_final` et `fig_ablation_appariee` plus tard | résultats publiés, figure différée |
| 14 | Diagnostic exploratoire | entonnoir et tableau court de `docs/diagnostic_final.md` ; aucune figure générée | texte disponible |
| 15 | Fine-tuning T3' | `fig_t3_schema.png` ; `fig_t3_sources`, `fig_t3_longueurs`, `fig_t3_depots` en annexe ; `fig_t3_resultats` plus tard | schémas disponibles, résultats différés |
| 16 | Démonstration | captures `docs/ui/analyse-direct-clair.png` et `docs/ui/rapport-clair.png` | hors script |
| 17 | Limites et menaces | `fig_limites.png` / `.svg` | disponible |
| 18 | Travaux futurs et synthèse | texte + case `[À COMPLÉTER]` | à composer dans le deck |

Règle de forme reprise de `docs/rapport/diapos_brouillon.md` : une idée par diapositive,
au plus une figure principale, 3 à 5 points affichés. Les résultats du final sont projetés
sous forme de tableau texte (diapositive 13) et le diagnostic exploratoire sous forme de
tableau court (diapositive 14) ; aucun checkpoint n'est lu, aucune figure n'est générée.
L'ablation et T3' restent `[À COMPLÉTER]`.

## Tests

```powershell
.venv/Scripts/python.exe -m pytest tests/test_figures.py -q
```

Les neuf tests écrivent des données **factices** dans des répertoires `tmp_path`, y
produisent les PNG/SVG, puis pytest les supprime. Aucun test ne lit un résultat réel de
`final`, d'ablation, T3' ou du kit d'explications.
