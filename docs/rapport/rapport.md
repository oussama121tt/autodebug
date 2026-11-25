# Rapport de projet — autodebug

**Agent de débogage autonome pour Python, 100 % local**

Date : 25 novembre 2026. Branche : `f-analyse`. Périmètre : rapport, localisation sur les paires
minées, étiquetage différé. Les mesures de l'agent sur `final.txt` et `ablation.txt` ne sont pas
encore disponibles ; leurs emplacements sont marqués `[À COMPLÉTER : …]`.

Convention de lecture : un chiffre est toujours accompagné de sa source et de son effectif. Ce qui
n'a pas été mesuré est écrit « non mesuré », jamais estimé. Les ensembles de `eval/sets/` sont figés :
leurs six SHA-256 ont été vérifiés le 25 novembre 2026 avant ce rapport.

---

## 1. Contexte et objectif

`autodebug` prend en entrée une issue GitHub et un dépôt Python, puis exécute un pipeline local :

1. **ingestion** de l'issue et de la spécification de tâche, sans patch ni test de référence ;
2. **indexation** du dépôt (symboles Python, recherche BM25, graphe d'appels) ;
3. **reproduction** du bogue par un test écrit par l'agent ;
4. **localisation** du code fautif (BM25, pile d'appels, SBFL Ochiai, fusion RRF) ;
5. **explication** de la cause racine ;
6. **génération et validation de patchs** (format SEARCH/REPLACE), puis sélection.

Le pipeline est décrit dans `src/autodebug/graph.py` et `src/autodebug/pipeline.py` ; l'anti-fuite
est centralisée dans `src/autodebug/task_spec.py::agent_view` et testée par
`tests/test_a1_guards.py`. La variante **A1** est ce pipeline ; **A0** est la baseline
`mini-swe-agent` (licence MIT) avec le même modèle, dans le même conteneur de tâche.

Contraintes du projet : Windows natif, Podman pour les images Linux, open source uniquement, aucun
appel LLM distant, aucun GPU loué. Le modèle de l'agent est **Qwen3.5-9B Q4_K_M**, servi par
`llama-server` en local (`scripts/llama-server.ps1`).

L'objectif de ce rapport est triple : décrire les données et le protocole, rassembler **tous les
résultats déjà mesurés** avec leur fichier source, et préparer l'analyse pré-enregistrée des
résultats finaux sans les extrapoler.

---

## 2. Données et ensembles

### 2.1 Sources

| Source | Rôle | Effectif ou révision |
|---|---|---|
| SWE-rebench, split `filtered` | base de l'inventaire principal | 6 542 lignes ; révision `89cdfbab…` |
| SWE-rebench, split `test` | jeu complet, non branché dans `eval/inventory.py` | 21 336 lignes, dont 6 518 éligibles après filtres |
| SWE-bench-Live | tâches récentes | révision `babb27e4…` |
| SWE-rebench-leaderboard | splits 2025-01 à 2026-03 | utilisé pour l'inventaire |
| `eval/sets/mined_pairs.jsonl` | paires issue → PR fusionnée, pour la localisation | 400 paires, 289 dépôts |

Le split `test` de SWE-rebench n'est **pas** branché dans `eval/inventory.py` : décision du chef de
projet, l'inventaire principal garde `filtered` (6 542 tâches). Le constat et l'outil séparé
`eval/inventory_full.py` sont documentés dans [`docs/F2_notes.md`](../F2_notes.md), sections 1 et 2.
Aucun ensemble figé n'a été modifié par ce constat.

### 2.2 Ensembles figés

Les six ensembles de mesure et les deux ensembles ajoutés sont figés. SHA-256 vérifiés le
25 novembre 2026 :

| Fichier | Taille | Rôle | SHA-256 (tronqué) |
|---|---:|---|---|
| `eval/sets/tuning.txt` | 20 | développement et réglage | `8f69332b…` |
| `eval/sets/final.txt` | 80 | évaluation finale A1 / A0 | `69657ffc…` |
| `eval/sets/compare.txt` | 20 | comparaison externe | `4f5b748e…` |
| `eval/sets/ablation.txt` | 60 | ablation (30 premières utilisées depuis le 25/11) | `5e42ac92…` |
| `eval/sets/loc200.txt` | 200 | localisation à grande échelle | `ceee797d…` |
| `eval/sets/synth60.txt` | 15 | pilote synthétique (boltons) | `bd55ec0b…` |
| `eval/sets/dev_easy.txt` | 40 | vraies tâches faciles, développement | `034b0146…` |
| `eval/sets/mined_pairs.jsonl` | 400 | paires issue → correction | `acfaa08f…` |

Les valeurs complètes sont dans [`docs/REPRISE.md`](../REPRISE.md), § 3, et
[`docs/avancement.md`](../avancement.md), § 2. Le hash de `mined_pairs.jsonl` est aussi vérifié par
`eval/loc_pairs.py --check`.

### 2.3 Qualité des données

- **SWE-rebench `filtered` / `test`** : le split `test` contient 14 748 lignes sans `docker_image` ;
  après les mêmes filtres, 6 518 tâches restent éligibles, contre 6 542 dans `filtered`. Les deux
  ensembles sont donc proches après filtrage, mais `filtered` ne dit pas quelles tâches ont été
  écartées ni pourquoi ([`docs/F2_notes.md`](../F2_notes.md), § 1).
- **`dev_easy`** : sur les 3 premières tâches traitées, 2 étaient invalides (installation échouée,
  `rc 1`), soit 66,7 % ; l'extrapolation naïve donnait 26,7 tâches invalides sur 40, au-dessus du
  seuil de 25 % ([`eval/results/dev_easy_validity.json`](../../eval/results/dev_easy_validity.json)).
  Le 25/11, l'outil `dev_easy_v2` a été abandonné ; `dev_easy` reste figé. L'hypothèse « les
  invalides sont hors du split `filtered` » a été **infirmée** : les 40 tâches sont dans `filtered`,
  y compris les deux invalides ([`docs/REPRISE.md`](../REPRISE.md), § 000000).
- **`NREL/hescore-hpxml`** : dépôt introuvable sur GitHub (« Repository not found ») ; l'existence
  de son image n'est pas mesurée. La tâche est exclue des mesures de localisation, jamais comptée
  comme échec.
- **Paires minées** : 392 issues sur 400 datent de novembre 2026 (biais temporel assumé) ; la
  reproductibilité des environnements n'est pas mesurée ; le qualificatif « Python » vient de la
  recherche GitHub et n'est pas revérifié. Aucun patch ni code de correction n'est stocké dans le
  JSONL ([`docs/F2_notes.md`](../F2_notes.md), § 5).

---

## 3. Architecture du système

### 3.1 Pipeline

| Étape | Fichier principal | Ce qui est mesuré |
|---|---|---|
| Ingestion, vue agent sans fuite | `src/autodebug/task_spec.py`, `graph.py` | liste des champs exposés à l'agent |
| Indexation | `src/autodebug/indexer/` | symboles, fichiers, temps d'indexation, cache |
| Reproduction | `src/autodebug/pipeline.py`, `prompts/reproduce.md` | test valide au sens des critères v2 |
| Localisation | `src/autodebug/localize.py`, `indexer/repo_index.py` | Acc@1, Acc@5, MRR au niveau fichier et symbole |
| Explication | `prompts/explain.md`, juge v2 | explication correcte (symbole + fichier + mécanisme) |
| Patch | `prompts/generate_patches.md`, `repair.py` | patch retenu, vérifié par reproduction et régression |
| Exécution isolée | `sandbox.py`, `sandbox_podman.py`, `podman_task.py` | FAIL_TO_PASS avant/après, reset |
| Évaluation | `eval/swe_harness.py`, `eval/e4_night.py` | résolu strict / ajusté, checkpoints |

L'indexeur utilise tree-sitter pour les symboles, `bm25s` pour la recherche lexicale, `networkx`
pour le graphe d'appels et un cache par SHA-256 du contenu de chaque fichier
(`data/cache/index/`). Limites connues : résolution des appels par nom (même fichier en priorité,
sinon au plus 5 cibles), pas d'analyse de types, symboles de niveau module absents par défaut.

La localisation combine BM25, la pile d'appels et SBFL Ochiai par fusion RRF. La variante de
localisation **v4** exclut les tests du corpus BM25 ; c'est le défaut de la localisation. La
recherche générale de la CLI garde les tests, car l'agent en a besoin pour la reproduction.

### 3.2 Modèle local

Décision : **Qwen3.5-9B Q4_K_M**, entièrement sur le GPU. Le 35B-A3B est écarté sur cette machine
(RAM libre de 0,3 à 0,5 Go pendant les mesures, lecture 5 fois plus lente). Mesures `llama-bench`
([`docs/avancement.md`](../avancement.md), § 9) :

| Modèle | Contexte | Lecture pp512 (t/s) | Génération (t/s) | VRAM pic |
|---|---|---:|---:|---:|
| 9B Q4_K_M | 4k | 2 043,7 ± 26,0 | 55,7 ± 0,4 (tg64) | 5 737 Mio |
| 9B Q4_K_M | 32k | 1 599,3 ± 3,4 | 46,2 ± 1,7 (tg64) | 6 241 Mio |
| 35B-A3B, `-ncmoe 24` | 4k | 320,1 | 45,7 | 6 856 Mio |
| 35B-A3B, `-ncmoe 24` | 32k | 450,5 | 39,6 | 7 160 Mio |

Machine : Intel Core i7-13650HX (20 cœurs logiques), 15,7 Go de RAM, NVIDIA RTX 5050 Laptop 8 Go,
Windows 11, Podman rootful. Le 35B reste un résultat de mesure, pas le modèle de l'agent.

### 3.3 Interface

Interface web locale FastAPI + Jinja2 + HTMX, hors ligne, sur `127.0.0.1:8765` ; écrans Système,
Analyse en direct et Rapport final. Elle n'entre pas dans les métriques de ce rapport ; ses tests
sont dans `tests/test_ui.py` ([`docs/ui.md`](../../docs/ui.md) sur la branche `ui`).

---

## 4. Protocole d'évaluation

### 4.1 Harnais et règle « résolu »

Le harnais SWE (`eval/swe_harness.py`, `docs/e1_harnais.md`) applique le patch de l'agent, puis le
`test_patch`, et exige que les `FAIL_TO_PASS` passent et que les `PASS_TO_PASS` restent verts.
Deux règles sont publiées quand elles diffèrent : **stricte** (tous les P2P doivent passer) et
**ajustée** (les P2P déjà en échec sur le code d'origine sont neutralisés). Une tâche dont
l'environnement est invalide — référence non résolue ou patch vide qui résout — est exclue du
dénominateur et comptée à part.

Le taux résolu est accompagné d'un intervalle de confiance à 95 % de Wilson. Les tâches non
lancées, interrompues ou sans checkpoint sont « non mesurées », jamais des échecs. Aucune
imputation.

### 4.2 Localisation

Pour `tuning.txt` et `loc200.txt`, la requête est le texte complet de l'issue ; la cible est
l'ensemble des fichiers `.py` non-test modifiés par le patch de référence. Les dépôts sont clonés
en mode léger (`--filter=blob:none`), un par un, puis supprimés. Les métriques sont Acc@1, Acc@5 et
MRR au niveau **fichier** : le rang d'un fichier est le meilleur rang de ses symboles.

Pour les **400 paires minées** (`eval/sets/mined_pairs.jsonl`), le protocole est fixé dans
[`eval/loc_pairs.py`](../../eval/loc_pairs.py) :

- requête = titre + corps de l'issue ; cible = fichiers `.py` hors tests listés par la PR ;
- variantes **v1** (tests dans le corpus BM25) et **v4** (tests exclus), sur le même commit de base ;
- IC 95 % par bootstrap (2 000 rééchantillonnages, graine 42) ;
- test de McNemar exact pour Acc@1 et Acc@5, différence de MRR appariée ;
- ventilation par nombre de fichiers `.py` modifiés : 1, 2–5, ≥ 6 ;
- checkpoint JSONL par paire, reprise après coupure, clones supprimés après chaque dépôt ;
- priorité basse du processus et des commandes Git, garde-fou disque à 150 Go libres.

### 4.3 Analyse pré-enregistrée de `final` et `ablation`

Le plan a été écrit **avant** l'ouverture des résultats de `final.txt` et `ablation.txt`
([`docs/analyse_prevue.md`](../analyse_prevue.md), 23 novembre 2026). Il fixe :

- le taux résolu comme métrique principale, avec IC de Wilson ;
- les métriques secondaires : reproduction, localisation (Acc@1, Acc@5, MRR), explication jugée
  par le juge v2, coût et temps (tertiaire) ;
- les sous-groupes : nature (bug / fonctionnalité), famille (12 familles + non classable), étendue
  (1 ligne / 1 fonction / plusieurs fonctions / plusieurs fichiers), source, mois, dépôt, taille du
  patch, nombre de `FAIL_TO_PASS`, présence d'un `test_patch` ;
- les comparaisons : McNemar exact pour les paires A1/A0 sur `final`, et entre variantes sur le même
  ensemble d'ablation ; aucun chiffre absolu issu de l'ablation ;
- la règle des sous-groupes de moins de 10 tâches : descriptifs seulement, mention « non concluant » ;
- la gestion des données manquantes et des environnements invalides, sans imputation.

L'ablation a été réduite le 25/11 aux **30 premières tâches** de `ablation.txt` : A1 gelé complet
contre A1 gelé sans pile d'appels ni SBFL (localisation BM25 seule), avec l'interrupteur
`AUTODEBUG_LOC=bm25` ajouté avant le gel ([`docs/REPRISE.md`](../REPRISE.md), § 0000000). Le plan du
23/11 prévoyait 60 tâches ; les deux versions sont signalées, la version courante est 30.

### 4.4 Étiquetage différé

L'étiquetage des tâches de `final` et `ablation` (nature, famille, étendue) suit
[`docs/analyse_prevue.md`](../analyse_prevue.md), § 1 et 2 : LLM local à température 0, deux passes
indépendantes (graine 42), désaccords marqués « à vérifier », échantillon humain de 30 tâches par
ensemble, relecture complète si le taux d'erreur dépasse 10 %. Il ne commence qu'après le tag
`gel-agent`, créé et poussé par l'agent d'évaluation. Les étiquettes ne sont jamais injectées dans
le contexte de l'agent évalué.

---

## 5. Résultats mesurés

### 5.1 Localisation BM25 au niveau fichier

**`tuning.txt`** (19 tâches mesurées sur 20) : une tâche exclue, `NREL/hescore-hpxml`, dépôt
introuvable. Source : [`localize_bm25_tuning_v1.json`](../../eval/results/localize_bm25_tuning_v1.json),
`v2`, `v3`, `v4`, et [`docs/avancement.md`](../avancement.md), § 3.

| Variante | Acc@1 | Acc@5 | MRR | Statut |
|---|---:|---:|---:|---|
| **v1** — symboles seuls | **0,5789** (11/19) | 0,7895 (15/19) | **0,6726** | défaut historique |
| v2 — pseudo-symbole module partout | 0,4737 (9/19) | 0,7368 (14/19) | 0,5874 | rejetée |
| v3 — module seulement si fichier sans autre symbole | 0,5263 (10/19) | 0,7368 (14/19) | 0,6106 | option `--module-fallback` |
| **v4** — v1 + tests exclus du corpus BM25 | **0,5789** (11/19) | **0,8421** (16/19) | **0,6788** | défaut de la localisation |

v4 est ≥ v1 sur les trois métriques, mais l'écart est mince : un seul passage de rang vers le top 5
(`conan-17387`, 6 → 4) et quatre reculs de rang. Sur 19 tâches, aucune conclusion significative n'est
tirée. Le pseudo-symbole module ne fait pas mieux, sous aucune forme.

**`loc200.txt`** (199 tâches mesurées sur 200 ; une exclue pour taille, 45 045 fichiers `.py`).
Sources : [`localize_bm25_loc200_v1.json`](../../eval/results/localize_bm25_loc200_v1.json) et
[`localize_bm25_loc200_v4.json`](../../eval/results/localize_bm25_loc200_v4.json).

| Variante | n | Acc@1 | IC 95 % | Acc@5 | IC 95 % | MRR | IC 95 % |
|---|---:|---:|---|---:|---|---:|---|
| v1 | 199 | 0,4271 | [0,3618 ; 0,4975] | 0,7337 | [0,6734 ; 0,7940] | 0,5686 | [0,5145 ; 0,6236] |
| v4 | 199 | 0,4121 | [0,3417 ; 0,4824] | 0,7437 | [0,6834 ; 0,8040] | 0,5627 | [0,5076 ; 0,6172] |

Comparaison `tuning` (19 tâches) / `loc200` (199 tâches), v1 : Acc@1 −15,2 points, Acc@5 −5,6 points,
MRR −10,4 points ([`docs/avancement.md`](../avancement.md), § 3bis). Les chiffres sur 19 tâches
étaient optimistes ; seuls ceux sur 199 tâches, avec IC, font foi.

**Paires minées (400)** — mesure en cours d'exécution au moment de la rédaction. Protocole et
script : [`eval/loc_pairs.py`](../../eval/loc_pairs.py). Résultats à reporter dans
[`eval/results/loc_pairs/loc_pairs.json`](../../eval/results/loc_pairs/loc_pairs.json) et
[`loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md).

| Variante | n | Acc@1 | IC 95 % | Acc@5 | IC 95 % | MRR | IC 95 % |
|---|---:|---:|---|---:|---|---:|---|
| v1 | `[À COMPLÉTER : n mesuré]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |
| v4 | `[À COMPLÉTER : n mesuré]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |

`[À COMPLÉTER : McNemar v1/v4 pour Acc@1 et Acc@5, Δ MRR apparié, ventilation par nombre de fichiers
modifiés (1 / 2–5 / ≥ 6), nombre de paires exclues et raisons.]`

### 5.2 Harnais et bac à sable

- **E1, harnais SWE** : référence **3/3** résolue, patch vide **0/3**, sur `construct-1040`,
  `datalad-next-134` et `sqllineage-550` (`eval/results/e1_harness.json`). Le harnais est donc
  sensible au patch de référence et ne valide pas un patch vide.
- **E1 étendu à SWE-bench-Live** : `pypsa-964` donne **0/1** avec le patch de référence : le test
  `test/test_io.py::test_netcdf_from_url` échoue aussi sur le code d'origine (176/177 P2P), donc
  l'environnement est invalide pour cette tâche (`eval/results/e1_harness_live.json`). La tâche est
  exclue, pas comptée comme échec de l'agent.
- **T4, bac à sable Podman** : critère atteint sur **2/2** tâches de `tuning.txt`
  (`construct-1040`, `favicon-17`) : FAIL_TO_PASS en échec avant le patch de référence, réussi
  après, `reset` propre et `git status` vide. Réseau coupé vérifié, images supprimées
  ([`docs/t4_podman.md`](../t4_podman.md)).

### 5.3 Agent sur les 27 jouets (Qwen3.5-9B)

Les 27 jouets couvrent 12 familles de bugs (24 nouveaux + 3 historiques), avec un test caché et un
oracle. Sources : `eval/results/toybugs_eval_9b_27_avant.json`,
`toybugs_eval_9b_27_apres.json`, et les passes F3 `toybugs_eval_9b_27_f3_*.json`. Le vérificateur
`scripts/verify_toybugs.py` passe **27/27**.

| Mesure | Avant F3 | Après F3 (`secours,fenetres,repro`) |
|---|---:|---:|
| Reproduction valide | 23/27 | 23/27 |
| Rang 1 | 6/27 | 3/27 |
| Rang top 5 | 27/27 | 27/27 |
| Explication correcte | 22/27 | 21/27 |
| Patch retenu et vérifié par reproduction | 22/27 | 20/27 |
| « Corrige vraiment » (test caché) | 20/27 | 18/27 |
| Durée totale | 557,2 s | 560,4 s |

La règle F3, fixée avant lecture des passes, comparait chaque correction à la passe `aucune` sur les
24 nouveaux jouets. Bruit B = 1 (un seul jouet bascule entre `aucune` et `aucune-bis`,
`bug_mutable_notes`). Effets nets : `secours` −1, `fenetres` −1, `repro` −1, « toutes » −2. La porte
F4 n'a donc **pas** été franchie par la règle ; une décision post hoc du chef de projet a néanmoins
jugé les trois corrections sur `dev_easy` plutôt que sur les jouets, car ceux-ci ne peuvent pas
exercer `secours` ni `fenetres` ([`docs/REPRISE.md`](../REPRISE.md), § 000 et § 00000,
[`eval/results/f3_decision.json`](../../eval/results/f3_decision.json)).

Lecture : les jouets sont trop peu nombreux et trop simples pour trancher ; le bruit B = 1 vient d'une
seule paire de passes et est probablement sous-estimé. Ces chiffres ne sont pas une évaluation sur de
vrais bugs.

### 5.4 Pilote synthétique `synth60` (15 cas, boltons)

Pilote classé **défectueux** : 7 issues sur 15 sont incohérentes avec le code d'origine, et le gel
n'a retenu que 15 cas sur 60, tous dans boltons ([`docs/diagnostic_synth60.md`](../diagnostic_synth60.md),
[`docs/synthetique.md`](../synthetique.md)). Résultats de la passe retenue (9B GPU, contexte 8192,
`eval/results/synth60.json`) :

| Mesure | 9B GPU | 2B CPU (comparaison) |
|---|---:|---:|
| Statuts | 15 ok | 8 ok, 7 timeouts |
| Reproduction | 7/15 = 47 % [20 % ; 73 %] | 4/15 = 27 % [7 % ; 47 %] |
| Acc@5 pipeline (cas reproduits) | 1/7 = 14 % [0 % ; 43 %] | 2/4 = 50 % [0 % ; 100 %] |
| Acc@5 BM25 (mêmes cas) | 1/7 = 14 % [0 % ; 43 %] | 1/4 = 25 % [0 % ; 75 %] |
| Patch retenu | 0/15 | 0/15 |
| Correction réelle (tests cachés) | 0/15 [Wilson 0 % ; 20 %] | 0/15 [Wilson 0 % ; 20 %] |
| Durée médiane par cas | 9,8 s | 66,7 s |

Aucun patch validé sur ce pilote : le taux de correction ne peut pas être mesuré au-delà de 0/15. Les
intervalles sont très larges (4 à 7 cas pour les Acc@5), et un seul dépôt est représenté. Le 9B
abandonne surtout à la validation (les patchs passent la régression mais échouent la reproduction),
pas sur un plantage.

### 5.5 E4 partiel sur `tuning.txt` (12/20 tâches)

Chiffres **partiels**, sur l'ensemble de développement, à ne pas citer comme évaluation
([`docs/analyse_tuning_a0_a1.md`](../analyse_tuning_a0_a1.md), `eval/results/tuning_a0_a1.json`) :

| Mesure | A1 | A0 |
|---|---:|---:|
| Tâches terminées | 12/20 | 12/20 (mêmes checkpoints) |
| Environnements valides | 11/20 (8 en règle stricte) | 11/20 |
| Résolu (règle stricte) | **0/11** | **non mesuré** |
| Reproduction | 3/11 | non mesuré |
| Acc@5 fichier | 3/11 (BM25 : 8/11) | non mesuré |
| Tâches mesurées pour A0 | — | 2 (0/2) |

Le « 0/13 pour les deux agents » n'est **pas** établi : un défaut du harnais E4 (diff passé par
`strip()`, saut de ligne final perdu, `git apply` rc 128) a rendu inapplicables les 9 diffs d'A0.
Le défaut est corrigé et `eval/e4_reeval_a0.py` réévalue les diffs sans relancer l'agent. Pour A1,
les premières causes d'échec sur les 11 tâches à environnement valide sont : non reproduit 6,
test faux 2, patch faux 3. Aucune tâche n'atteint l'évaluation du patch.

### 5.6 Temps, coût et disque

| Mesure | Valeur | Source |
|---|---|---|
| Localisation v1, `tuning` | 0,1 à 19,5 s d'indexation par commit ; moyenne 5,1 s par tâche ; 181 s pour la passe v2 | `docs/avancement.md`, § 3 |
| Jouets 27, 9B | 557 à 580 s selon la passe | JSON `toybugs_eval_9b_27_*` |
| `synth60`, 9B | médiane 9,8 s par cas terminé ; timeouts 2B à 240 s | `eval/results/synth60.json` |
| E4, par tâche valide | 25 à 50 min (estimation de reprise, non mesurée sur les 12 terminées) | `docs/REPRISE.md`, § 5 |
| Appels LLM, jetons | **non mesuré** (pas de compteur consolidé dans les résultats cités) | — |
| Disque C: au 25/11 | 183,7 Go libres ; garde-fou 150 Go pour la mesure de localisation | mesure de session |

---

## 6. Analyse pré-enregistrée de `final` et `ablation` — à compléter

État au 25 novembre 2026 : le tag `gel-agent` **n'existe pas encore** sur origin (vérifié par
`git fetch --tags` et `git tag --list`). La file d'attente continue de l'agent d'évaluation n'a pas
fini de choisir la configuration ; aucune lecture de `final.txt`, `ablation.txt` ni de leurs
résultats détaillés n'a été faite pour ce rapport. Les chiffres intermédiaires de `dev_easy` ne sont
pas des résultats publiables et ne sont pas repris ici.

Les tableaux ci-dessous seront remplis **après** la fin des passes, sans changer les règles ni les
sous-groupes. Toute métrique ajoutée après coup sera marquée « exploratoire ».

### 6.1 Évaluation finale A1 / A0 (`final.txt`, 80 tâches)

| Mesure | A1 (gelé) | A0 (baseline) | Comparaison |
|---|---:|---:|---|
| Tâches mesurées | `[À COMPLÉTER]` | `[À COMPLÉTER]` | appariées par tâche |
| Environnements invalides | `[À COMPLÉTER]` | `[À COMPLÉTER]` | exclus, avec raison |
| Résolu, règle stricte | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER : McNemar exact, p]` |
| Résolu, règle ajustée | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER : McNemar exact, p]` |
| IC 95 % de Wilson | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |
| Reproduction | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |
| Acc@1 / Acc@5 / MRR fichier | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |
| Explication correcte (juge v2) | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |
| Coût, durée | `[À COMPLÉTER]` | `[À COMPLÉTER]` | tertiaire |

### 6.2 Ablation (30 premières tâches de `ablation.txt`)

| Mesure | A1 gelé complet | A1 gelé, BM25 seul (`AUTODEBUG_LOC=bm25`) | Comparaison |
|---|---:|---:|---|
| Tâches mesurées | `[À COMPLÉTER]` | `[À COMPLÉTER]` | mêmes 30 tâches |
| Résolu | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER : McNemar exact, p]` |
| Reproduction | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |
| Acc@1 / Acc@5 / MRR | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |
| Explication | `[À COMPLÉTER]` | `[À COMPLÉTER]` | — |

Aucune comparaison entre `final` et `ablation` ne sera faite : ensembles différents, fenêtres
différentes, aucune inférence absolue depuis l'ablation.

### 6.3 Sous-groupes et étiquettes

`[À COMPLÉTER : tableaux par nature, famille, étendue, source, mois, dépôt, taille du patch, nombre
de FAIL_TO_PASS, présence d'un test_patch ; effectifs et taux, sans test pour les sous-groupes de
moins de 10 tâches.]`

`[À COMPLÉTER : taux d'accord humain sur l'échantillon de 30 tâches par ensemble (graine 42),
désaccords entre les deux passes LLM, taux de « non classable », SHA-256 des fichiers d'étiquettes
avant ouverture des résultats.]`

---

## 7. Limites et menaces

1. **Tailles d'échantillon** : `final` = 80, ablations = 30 (au lieu de 60 dans le plan initial),
   `synth60` = 15, jouets = 27. Les IC sont larges ; les sous-groupes fins ne sont pas concluants.
2. **Biais temporel des paires minées** : 392 issues sur 400 datent de novembre 2026. Les résultats
   de localisation décrivent cette fenêtre, pas l'évolution des dépôts.
3. **Localisation au niveau fichier** : un fichier correct avec un symbole faux compte comme
   réussi ; BM25 est purement lexical et une issue qui ne reprend pas les identifiants du code peut
   échouer sans que le dépôt soit en cause. La variante v4 n'est pas significativement meilleure que
   v1 sur `loc200`.
4. **Reproductibilité des environnements** : l'existence des images Docker n'est pas vérifiée sur un
   registre pour tous les ensembles ; `dev_easy` a montré 2 installations échouées sur 3 tâches
   traitées. Les tâches invalides sont exclues, ce qui peut biaiser la comparaison si les causes
   d'invalidité diffèrent entre bras.
5. **A0 non mesuré sur `tuning`** : le défaut `strip()` du harnais invalide les 9 diffs concernés.
   Tant que la réévaluation n'est pas terminée, aucune conclusion A0/A1 n'est possible sur cet
   ensemble.
6. **Jouets et `synth60`** : les jouets sont synthétiques et peu nombreux ; `synth60` est un pilote
   défectueux (7 issues incohérentes sur 15, un seul dépôt). Aucun des deux ne représente les vrais
   bugs.
7. **Étiquettes LLM** : elles seront imparfaites même après vérification humaine ; le taux d'accord
   sera publié et la relecture étendue si l'erreur dépasse 10 %. Les familles et l'étendue décrivent
   le patch, pas sa difficulté.
8. **Anti-fuite** : elle est testée pour A1, mais repose sur la séparation des processus et sur la
   liste des champs exposés ; une fuite par les prompts ou par un journal n'est pas mesurée ici.
9. **Matériel et outils** : une seule machine Windows, un seul GPU 8 Go, Podman rootful. Les temps
   ne sont pas transposables à un autre poste. La recherche dense (Qwen3-Embedding-0.6B) n'est pas
   implémentée ; le LoRA n'est pas entraîné.
10. **Ce qui n'est pas mesuré** : coût en jetons consolidé, taux de réussite par dépôt (les tableaux
    par dépôt seront descriptifs), qualité des explications au-delà du juge v2, robustesse à des
    issues non anglophones, et généralisation à des dépôts hors Python.

---

## 8. Conclusion et prochaines étapes

### 8.1 Ce qui est établi

- Le harnais SWE est valide sur les trois tâches de contrôle (référence 3/3, patch vide 0/3) et le
  bac à sable Podman atteint le critère sur 2/2 tâches réelles.
- La localisation BM25 au niveau fichier est mesurée sur 199 tâches réelles : Acc@1 0,4271
  [0,3618 ; 0,4975], Acc@5 0,7337 [0,6734 ; 0,7940], MRR 0,5686 [0,5145 ; 0,6236] en v1. Les
  chiffres sur 19 tâches de `tuning` étaient optimistes d'environ 15 points en Acc@1.
- Sur les 27 jouets, l'agent reproduit 23 cas, fournit un patch vérifié par reproduction sur 20 à
  22 cas selon la configuration, et corrige réellement 18 à 20 cas. Ces chiffres ne valent pas pour
  de vrais bugs.
- Le pilote `synth60` ne produit aucun patch validé (0/15) et est classé défectueux ; il ne sert plus
  à régler l'agent.

### 8.2 Ce qui n'est pas encore établi

- Le taux de résolution sur de vrais bugs : A1 est à 0/11 sur les tâches valides de `tuning`, mais
  l'ensemble est partiel (12/20) et A0 n'est pas mesuré. Aucune conclusion A0/A1 n'est possible.
- L'effet des corrections F3 sur `dev_easy` : la file d'attente continue n'a pas fini ; les
  chiffres intermédiaires ne sont pas publiables.
- Les résultats sur `final.txt` (80 tâches) et l'ablation réduite (30 tâches) : sections 6.1 et 6.2
  restent `[À COMPLÉTER]`.
- L'étiquetage nature / famille / étendue : bloqué tant que le tag `gel-agent` n'est pas poussé.

### 8.3 Prochaines étapes

1. Terminer la mesure de localisation sur les 400 paires minées (`eval/loc_pairs.py`), remplir le
   tableau de la section 5.1 et publier les exclusions.
2. Attendre le tag `gel-agent` ; alors seulement, étiqueter `final.txt` et les 30 tâches de
   l'ablation, figer et hasher les étiquettes avant d'ouvrir les résultats.
3. Laisser l'agent d'évaluation terminer la file continue (configuration gelée, `final`, ablation),
   sans lire ses résultats détaillés avant la fin.
4. Remplir les sections 6.1 à 6.3 avec les taux, IC de Wilson, McNemar et sous-groupes prévus ;
   marquer toute analyse ajoutée après coup comme exploratoire.
5. Décider, sur ces chiffres seulement, de la suite : consolidation du pipeline, recherche dense,
   ou arrêt de l'axe « agent » au profit de la localisation.

### 8.4 État des livrables de cette session

| Livrable | État | Emplacement |
|---|---|---|
| Rapport de projet | rédigé, résultats finaux en attente | `docs/rapport/rapport.md` |
| Mesure de localisation sur 400 paires | script écrit, mesure en cours | `eval/loc_pairs.py`, `eval/results/loc_pairs/` |
| Étiquettes `final` / `ablation` | bloqué par l'absence du tag `gel-agent` | `eval/labels/` (à créer) |
| Ensembles figés | inchangés, 6 SHA-256 vérifiés | `eval/sets/` |

---

### Sources principales

- [`docs/REPRISE.md`](../REPRISE.md) — règles, état exact, décisions, file continue.
- [`docs/analyse_prevue.md`](../analyse_prevue.md) — plan pré-enregistré de `final` et `ablation`.
- [`docs/F2_notes.md`](../F2_notes.md) — inventaire complet, `dev_easy`, paires minées.
- [`docs/avancement.md`](../avancement.md) — mesures historiques, localisation, machine, modèle.
- [`docs/analyse_tuning_a0_a1.md`](../analyse_tuning_a0_a1.md) — E4 partiel A0/A1.
- [`docs/diagnostic_synth60.md`](../diagnostic_synth60.md), [`docs/synthetique.md`](../synthetique.md)
  — pilote synthétique.
- [`docs/t4_podman.md`](../t4_podman.md) — bac à sable Podman.
- [`eval/results/`](../../eval/results/) — JSON et Markdown de toutes les mesures citées.
- [`eval/loc_pairs.py`](../../eval/loc_pairs.py) — protocole et code de la mesure sur 400 paires.
