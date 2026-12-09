# Rapport de projet — autodebug

**Agent de débogage autonome pour Python, 100 % local**

Date : 9 décembre 2026. Branche : `f-agent` (fusion de `f-integration`). Périmètre : rapport
final, mesure de localisation sur les 400 paires minées, étiquetage de `final` / `ablation`,
évaluation finale, fine-tuning T3', évaluation des explications et complément exploratoire
« pré-traitement et embeddings ». L'ablation n'a pas été complétée (arrêtée le 26/11 avec 0 tâche
terminée, § 4.3 et § 6.2).

Convention de lecture : un chiffre est toujours accompagné de sa source et de son effectif. Ce qui
n'a pas été mesuré est écrit « non mesuré », jamais estimé. Les ensembles de `eval/sets/` sont figés :
leurs huit SHA-256 ont été revérifiés le 25 novembre 2026 avant la clôture.

### Résumé de cette session (R / L / T / T3' / E)

- **R** — le rapport rassemble les résultats mesurés et leurs sources ; aucune valeur n'est
  inventée. Voir les sections 5 à 10.
- **L** — mesure terminée sur 399 des 400 paires minées (1 dépôt introuvable, exclu) : v1 et v4
  sont équivalents en Acc@1, Acc@5 et MRR. Voir la section 5.1 et
  [`eval/results/loc_pairs/loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md).
- **T** — 140 étiquettes figées après confirmation du tag `gel-agent` : 80 `final`, 60 `ablation`,
  une passe manuelle déterministe, accord inter-passes et accord humain « non mesurés ». Voir
  la section 6.3 et [`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl).
- **T3'** — 2B + LoRA **5/39** contre 2B base **6/39**, McNemar p = **1,0000** : résultat négatif,
  la règle pré-enregistrée n'est pas remplie. L'analyse exploratoire de l'échec est publiée
  (§ 7.8.1) : réponses coupées en boucle, fixtures apprises, prompts plus longs qu'à
  l'entraînement. Voir la section 7.
- **E** — 21 paires d'explications, deux annotateurs LLM : préférences 4 / 4 / 13 égalités chez
  chacun, accord inter-annotateurs kappa 0,19 à 0,60 selon le critère, Wilcoxon non informatif,
  aucune supériorité démontrée ; accord humain non mesuré. Voir la section 8.5.
- **NLP** (exploratoire) — sur `loc200`, retirer les mots vides améliore un peu BM25 (Acc@5 fichier
  0,744 → 0,794) ; stemming et lemmatisation ne changent presque rien ; les embeddings statiques
  moyens (Word2Vec, FastText, GloVe) font nettement moins bien (0,51 à 0,52). Voir la section 5.7.
- **Fil rouge** — la capacité du modèle local limite le système (correctifs, explications, T3') ;
  la localisation et la reproduction fonctionnent en partie. Voir la section 10.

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

### 1.1 Correspondance avec le programme du cours

| Semaine | Thème du cours | Ce que le projet en fait | Mesure ou preuve | Section |
|---|---|---|---|---|
| S1 | Introduction au NLP | Tâche de langage naturel vers code : une issue GitHub en anglais devient un test, une localisation, une explication et un patch | Final A1 / A0 sur 80 tâches réelles | § 1, § 6.1 |
| S2 | Pré-traitement | Tokenisation des identifiants (snake_case, CamelCase) pour BM25 ; mots vides, stemming Porter et lemmatisation WordNet évalués | `loc200` : Acc@5 fichier 0,744 → 0,794 sans mots vides | § 4.2, § 5.1, § 5.7 |
| S3 | Embeddings de mots | Word2Vec skip-gram et FastText entraînés sur le code, GloVe 6B pré-entraîné ; recherche par moyenne TF-IDF et fusion RRF ; voisins et hors-vocabulaire | `loc200` : Acc@5 fichier 0,51 à 0,52 contre 0,744 pour BM25 | § 5.7 |
| S4 | Transformers | Qwen3.5-9B et 2B (agent, juge de reproduction, explications), gpt-oss-20b (juge des explications), servis en local par llama.cpp | Modèles, quantification, contexte 32k | § 3.2, § 7, § 8 |
| S5 | LLM : avantages et limites | Pipeline structuré A1 contre agent libre A0 avec le même modèle ; diagnostic des échecs | A1 0/79, A0 3/79 ; causes d'échec ; diagnostic exploratoire | § 6.1, § 10 |
| S6 | Prompt engineering, RAG, fine-tuning | Prompts figés par nœud ; RAG sur le code (BM25, graphe d'appels, SBFL, fenêtres) ; LoRA du 2B pour la reproduction | T3' : 5/39 contre 6/39 (p = 1,0) | § 3.1, § 7 |
| S7 | Validation | Ensembles figés et hashés, analyse pré-enregistrée, IC Wilson et bootstrap, McNemar, Wilcoxon, kappa, écarts datés | `docs/analyse_prevue.md` § 6 | § 2.2, § 4, § 8 |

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

**Entrées de dépôt** (`src/autodebug_entree/`, hors du périmètre gelé). L'entrée « dossier local »
copie un dossier sans `.git` dans `data/inputs/<nom>/` et lance `run_case` sur la copie ; elle est
montrée en démonstration. L'entrée « lien GitHub » (`--repo-url`, clone superficiel, `.git` neuf)
est **implémentée et testée unitairement** (`tests/test_github_input.py`,
`tests/test_github_interface.py`), mais **non validée de bout en bout**. Cause : ce chemin ne
construit **aucun environnement** pour le dépôt cloné. `run_case` y est appelé sans bac à sable
Podman, et les tests s'exécutent avec l'interpréteur de l'outil, sans les dépendances du dépôt.
Essai réel du 09/12/2026 sur `more-itertools` (dépôt sans dépendance), issue rédigée pour l'essai
(`chunked(iterable, 0)` devrait lever `ValueError`), 9B local :
- clone, indexation et reproduction réussis (test au 1er essai) ;
- `chunked` et `ichunked` dans le top 5 de la localisation ;
- explication vide deux fois, d'où l'abandon après **575 s**, dont **557 s** de localisation ;
- rapport produit, sans erreur d'infrastructure.

Un dépôt avec dépendances échouerait à l'import. L'entrée est retirée de la démonstration et des
diapositives.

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

**Écart au protocole, daté du 26 novembre 2026.** L'ablation réduite (30 tâches, A1 complet contre
localisation BM25 seule) a été lancée le 26/11 à 01:48 puis **arrêtée vers 01:55 pour raison de
temps** : **0 tâche terminée**, aucun résultat compté. Avec **0 résolution sur le final (0/79)**,
elle n'aurait pas eu d'effet mesurable sur les résolutions. À la place, la comparaison de
localisation A1 contre BM25 seul est rapportée sur les **79 tâches valides du final** : Acc@5
fichier **58 contre 57**, Acc@5 fonction **37 contre 34**. Elle ne mesure pas l'effet de la
localisation sur le reste du pipeline. `[P] [R] [F]`

### 4.4 Étiquetage différé

L'étiquetage des tâches de `final` et `ablation` (nature, famille, étendue) suit les définitions de
[`docs/analyse_prevue.md`](../analyse_prevue.md), § 1 : nature, 12 familles plus `non classable`, et
règles d'étendue. Le tag `gel-agent` a été confirmé sur `origin` (`ce6fcc4a…`) avant le début de
l'étiquetage. Les étiquettes ne sont jamais injectées dans le contexte de l'agent évalué.

**Écart au protocole de méthode (§ 2 du plan), daté du 25 novembre 2026.** Le plan prévoyait un LLM
local en deux passes indépendantes. Cette mission interdit `llama-server` et les sous-agents étaient
indisponibles (quota atteint) : une **passe manuelle déterministe** a été appliquée, avec la même
entrée que le proposeur prévu (`problem_statement`, patch de référence, chemins modifiés) et sans
`test_patch`, listes `FAIL_TO_PASS` / `PASS_TO_PASS` ni résultat de run. Les deux passes, les
désaccords inter-passes et la relecture humaine n'ont pas eu lieu : ils sont rapportés
« non mesurés », pas comme un accord de 100 %. L'échantillon de 30 tâches par ensemble a été tiré
(graine 42) mais non relu ; la règle de relecture complète au-delà de 10 % d'erreur n'a donc pas pu
être déclenchée. Voir la section 6.3 et [`eval/labels/echantillon_humain.md`](../../eval/labels/echantillon_humain.md).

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

**Paires minées (400)** — mesure **terminée** : 399 paires mesurées, 1 paire exclue. Protocole et
script : [`eval/loc_pairs.py`](../../eval/loc_pairs.py). Résultats complets dans
[`eval/results/loc_pairs/loc_pairs.json`](../../eval/results/loc_pairs/loc_pairs.json) et
[`loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md).

| Variante | n | Acc@1 | IC 95 % | Acc@5 | IC 95 % | MRR | IC 95 % |
|---|---:|---:|---|---:|---|---:|---|
| v1 | 399 | 0,5915 | [0,5439 ; 0,6391] | 0,8221 | [0,7845 ; 0,8571] | 0,6914 | [0,6542 ; 0,7289] |
| v4 | 399 | 0,5890 | [0,5439 ; 0,6341] | 0,8221 | [0,7845 ; 0,8596] | 0,6892 | [0,6527 ; 0,7257] |

**Comparaison v1 / v4 (paires appariées, n = 399).** Acc@1 : 9 paires où v1 seul, 8 où v4 seul,
McNemar exact p = 1,0000. Acc@5 : 3 et 3, p = 1,0000. MRR : Δ (v4 − v1) = −0,0022, IC 95 %
apparié [−0,0136 ; 0,0095]. Les deux variantes sont équivalentes sur ces 399 paires.

**Ventilation par nombre de fichiers `.py` de la PR.** IC 95 % par bootstrap (2 000
rééchantillonnages, graine 42), calculés par tranche ; les tranches sont descriptives et aucune
comparaison de significativité n'est faite entre elles.

| Fichiers | n | v1 Acc@1 [IC 95 %] | v1 Acc@5 [IC 95 %] | v1 MRR [IC 95 %] | v4 Acc@1 [IC 95 %] | v4 Acc@5 [IC 95 %] | v4 MRR [IC 95 %] |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 147 | 0,5646 [0,4830 ; 0,6463] | 0,7891 [0,7279 ; 0,8505] | 0,6656 [0,6031 ; 0,7312] | 0,5714 [0,4898 ; 0,6531] | 0,7891 [0,7279 ; 0,8505] | 0,6676 [0,6046 ; 0,7329] |
| 2 à 5 | 177 | 0,6215 [0,5537 ; 0,6894] | 0,8249 [0,7684 ; 0,8757] | 0,7087 [0,6526 ; 0,7648] | 0,5932 [0,5254 ; 0,6667] | 0,8249 [0,7684 ; 0,8757] | 0,6936 [0,6370 ; 0,7483] |
| 6 et plus | 75 | 0,5733 [0,4667 ; 0,6803] | 0,8800 [0,8000 ; 0,9467] | 0,7010 [0,6170 ; 0,7826] | 0,6133 [0,5063 ; 0,7200] | 0,8800 [0,8000 ; 0,9467] | 0,7209 [0,6378 ; 0,8016] |

Une paire est exclue : `mjarlund/agentd#issue-48` (dépôt introuvable sur GitHub). 23 cibles n'ont
aucun symbole indexé dans les deux variantes et sont comptées comme échecs (rang infini, RR nul).
Durée cumulée des 399 paires : 6 668 s ; médiane 5,3 s par paire (indexation v1 + v4 comprises,
cache d'index partagé). Source : [`eval/results/loc_pairs/loc_pairs.json`](../../eval/results/loc_pairs/loc_pairs.json)
et [`loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md).

Lecture : l'exclusion des tests du corpus BM25 (v4) ne change rien de mesurable sur ces paires
récentes et variées ; le résultat confirme celui de `loc200` (v4 ≥ v1 d'un demi-point en Acc@5, sans
significativité). La localisation est meilleure ici (Acc@1 0,59 contre 0,43 sur `loc200`), sans
qu'on puisse attribuer la différence à une cause unique : les issues sont plus récentes et plus
détaillées, et les cibles sont connues par construction.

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

#### 5.3.1 Agent gelé sur les jouets : bugs contrôlés contre bugs réels (exploratoire)

Analyse **ajoutée après le final** (09/12/2026), sans aucune modification de l'agent (`gel-agent`,
F3 `secours,fenetres`, 9B local). Les tableaux précédents portent sur des versions d'avant le gel ;
seuls ceux-ci sont ceux de l'agent gelé. Source :
[`eval/results/toybugs_final/toybugs_final.md`](../../eval/results/toybugs_final/toybugs_final.md)
(détail par cas et par famille) ; écart daté dans `docs/analyse_prevue.md` § 6. IC 95 % de Wilson.

| Mesure | Jouets, agent gelé | dont simples | dont difficiles | Final, vrais bugs (§ 6.1) |
|---|---|---|---|---|
| Reproduit | 23/27 [68 ; 94 %] | 14/15 | 9/12 | 22/79 [19 ; 39 %] |
| Bonne fonction dans le top 5 | 27/27 [88 ; 100 %] | 15/15 | 12/12 | 37/79 [36 ; 58 %] |
| Correctif vérifié par reproduction | 23/27 [68 ; 94 %] | 14/15 | 9/12 | aucun patch sélectionné |
| Correct (test caché / harnais SWE) | 20/27 [55 ; 87 %] | 13/15 | 7/12 | 0/79 [0 ; 5 %] |

Durée : 512 s pour les 27 jouets. Échecs de reproduction : les deux jouets « gestion d'erreur »,
`bug_api_json` et `bug_retour_scan`. Trois correctifs vérifiés par la reproduction échouent au
test caché : `bug_exception_config`, `bug_none_price` et `bug_types_quantity`. Le test de
reproduction de l'agent ne garantit donc pas un correctif juste.

**Lecture.** Sur des bugs contrôlés (un seul fichier, quelques fonctions, issue précise), le même
agent gelé localise toujours et corrige 74 % des cas. Sur de vrais dépôts, il reproduit 28 % des
tâches et n'en résout aucune. L'écart vient de la taille et de la complexité des dépôts réels, du
flou des issues et des environnements. Ce n'est pas une différence de configuration. Les jouets
valident la chaîne de bout en bout, pas la performance sur de vrais bugs (§ 10.0).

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

### 5.7 Pré-traitement et embeddings de mots (complément exploratoire, `loc200`)

**Exploratoire, sans règle de succès** : étude comparative ajoutée le 09/12/2026 pour couvrir les
semaines 2 (pré-traitement) et 3 (embeddings de mots) du cours. Elle ne modifie ni l'agent gelé ni
aucun résultat existant. Source unique de tous les chiffres de cette section :
[`eval/results/nlp_complement/rapport.md`](../../eval/results/nlp_complement/rapport.md) et
`resultats.json` (commit `10d8543`), scripts `eval/nlp_complement/`.

**Protocole.** Ensemble `loc200` (199 tâches mesurées ; vérité : fichiers `.py` non-test du patch
de référence, et au niveau fonction le symbole le plus interne contenant chaque ligne modifiée,
198 tâches). Les symboles sont extraits par l'indexeur de l'agent gelé, appelé sans modification :
le rang v4 recalculé est **identique au rang publié pour 199/199 tâches**. Référence : BM25 v4.
Variantes appliquées à l'issue **et** aux symboles : (a) mots vides anglais retirés (NLTK) ;
(b) stemming Porter ; (c) lemmatisation WordNet ; (d) mots vides + lemmes + Porter. Embeddings
(dimension 100) : Word2Vec skip-gram et FastText entraînés sur le code des dépôts de `loc200`
(identifiants découpés, docstrings, commentaires ; ni issue, ni patch, ni tests ; 235 407 phrases,
34,4 millions de mots), GloVe 6B 100d pré-entraîné ; vecteur = moyenne pondérée TF-IDF, cosinus ;
puis fusion RRF BM25 + Word2Vec. IC 95 % bootstrap (10 000, graine 42) ; McNemar exact sur Acc@5
contre la référence, **non corrigé** pour les 8 comparaisons.

| Méthode | Acc@5 fichier [IC 95 %] | MRR fichier | Acc@5 fonction [IC 95 %] | MRR fonction | McNemar Acc@5 fichier (réf. seule / var. seule) |
|---|---|---:|---|---:|---|
| BM25 v4 (référence) | 0,744 [0,683 ; 0,804] | 0,563 | 0,490 [0,424 ; 0,561] | 0,350 | — |
| (a) mots vides retirés | 0,794 [0,734 ; 0,849] | 0,604 | 0,515 [0,444 ; 0,581] | 0,372 | 5 / 15, p = 0,041 |
| (b) stemming Porter | 0,759 [0,699 ; 0,814] | 0,562 | 0,495 [0,424 ; 0,561] | 0,359 | 5 / 8, p = 0,581 |
| (c) lemmatisation WordNet | 0,754 [0,694 ; 0,814] | 0,566 | 0,490 [0,419 ; 0,561] | 0,347 | 7 / 9, p = 0,804 |
| (d) mots vides + lemmes + Porter | 0,799 [0,744 ; 0,854] | 0,607 | 0,515 [0,444 ; 0,586] | 0,381 | 5 / 16, p = 0,027 |
| Word2Vec skip-gram (code) | 0,513 [0,442 ; 0,583] | 0,379 | 0,237 [0,177 ; 0,298] | 0,185 | 56 / 10, p < 0,001 |
| FastText (code) | 0,523 [0,452 ; 0,593] | 0,378 | 0,227 [0,172 ; 0,288] | 0,164 | 56 / 12, p < 0,001 |
| GloVe 6B 100d | 0,513 [0,442 ; 0,583] | 0,337 | 0,172 [0,121 ; 0,227] | 0,133 | 58 / 12, p < 0,001 |
| RRF BM25 + Word2Vec | 0,603 [0,538 ; 0,673] | 0,433 | 0,353 [0,288 ; 0,424] | 0,237 | 36 / 8, p < 0,001 |

Exemples de tokens : `getUserNames` → `getusernames get user names` (référence) ; avec Porter
`getusernam get user name` ; avec lemmes `getusernames get user name`. Voisins les plus proches de
`timeout` : Word2Vec *touchtime, settimeout, recvtimeout, gettimeout, retries* ; FastText
*wtimeout, ctimeout, recvtimeout, idletimeout, timeouts* ; GloVe *timeouts, intermission, buzzer,
halftime, time-out*. Hors vocabulaire : 9,3 % des sous-mots des issues sont absents de GloVe,
4,4 % de Word2Vec ; FastText leur donne un vecteur par n-grammes. **67 %** des 110 682 mots du
vocabulaire du code sont absents de GloVe.

**Lecture.** Retirer les mots vides aide un peu au niveau fichier (+5 points d'Acc@5, 15 tâches
gagnées contre 5) ; stemming et lemmatisation seuls ne changent presque rien, car le découpage des
identifiants donne déjà des mots courts. Aucun écart ne survit à une correction de Bonferroni
(seuil 0,006). Les embeddings statiques moyens perdent 22 à 24 points d'Acc@5 fichier : la moyenne
efface les mots rares et discriminants (noms de fonctions, messages d'erreur) que BM25 exploite, et
la fusion RRF dégrade aussi la référence. Cela soutient le choix d'une localisation lexicale pour
l'agent. Limites : corpus petit (157 dépôts), 5 époques sans réglage, moyenne de vecteurs naïve ;
l'agent gelé n'est pas modifié (retirer les mots vides serait à évaluer sur un nouvel ensemble).

---

## 6. Analyse pré-enregistrée de `final` et `ablation`

État au 9 décembre 2026 : le tag `gel-agent` est **confirmé sur `origin`** (`ce6fcc4a8875…`). Les
étiquettes T sont figées et hashées (section 6.3). Les résultats du final (**80/80** terminées) sont
établis et repris en 6.1. L'ablation n'a pas été mesurée : **arrêtée le 26/11 avec 0 tâche
terminée** (§ 6.2). Les chiffres intermédiaires de l'agent sur `dev_easy` ne sont pas repris ici ;
les résultats T3' sur `dev_easy` sont rapportés en § 7.

Les croisements de la section 6.3 restent descriptifs ; toute métrique ajoutée après coup sera
marquée « exploratoire ».

### 6.1 Évaluation finale A1 / A0 (`final.txt`, 80 tâches)

Cadre : `final.txt` (80 tâches), A1 au tag `gel-agent`, configuration F3 = `secours,fenetres`,
modèle local Qwen3.5-9B Q4_K_M, contexte 32k ; A0 = mini-swe-agent 2.4.6, même modèle et même
conteneur de tâche. Sources : `[F]` `eval/results/final.md` (`bd72e5b`) ; `[R]` `docs/REPRISE.md`
(`4f78962`) ; `[P]` `docs/analyse_prevue.md` § 6 (`bb8d2bd`) ; `[C]`
`eval/results/diagnostic_final/candidats.json` (`588bbc7`) ; `[D]` `docs/diagnostic_final.md`
(`744e83e`).

**Résolu : A1 contre A0**

| Mesure | Règle stricte | Règle ajustée | Source |
|---|---:|---:|---|
| Tâches | 73 | 79 | `[F]` |
| Résolu A1 | 0/73 = 0 % [Wilson 95 % : 0 ; 5 %] | 0/79 = 0 % [Wilson 95 % : 0 ; 5 %] | `[F]` |
| Résolu A0 (évaluations fiables) | 3/73 = 4 % [Wilson 95 % : 1 ; 11 %] ; non mesuré : 0 | 3/79 = 4 % [Wilson 95 % : 1 ; 11 %] ; non mesuré : 0 | `[F]` |
| McNemar exact A0 seul / A1 seul | 73 paires, 3 / 0, p = 0,25 | 79 paires, 3 / 0, p = 0,25 | `[F]` |

Règles : **stricte** = patch + `test_patch`, tous les `FAIL_TO_PASS` et tous les `PASS_TO_PASS`
passent ; **ajustée** = tous les `FAIL_TO_PASS` et les `PASS_TO_PASS` qui passent avec la référence
ici. `[F]`

**Reproduction et localisation (tâches à environnement valide)**

| Mesure | A1 | BM25 seul | Source |
|---|---:|---:|---|
| Reproduction | 22/79 = 28 % [Wilson 95 % : 19 ; 39 %] | — | `[F]` |
| Acc@5 fichier | 58/79 = 73 % [Wilson 95 % : 63 ; 82 %] | 57/79 = 72 % [Wilson 95 % : 61 ; 81 %] | `[F]` |
| Acc@5 fonction | 37/79 = 47 % [Wilson 95 % : 36 ; 58 %] | 34/79 = 43 % [Wilson 95 % : 33 ; 54 %] | `[F]` |

Acc@1 et MRR ne figurent pas dans `final.md` : ils ne sont pas rapportés ici. Une tâche non
reproduite a des candidats seulement avec la correction `secours` (liste tirée de l'issue, sans
exécuter de test). `[F]`

**Environnements**

- Terminées : **80/80** ; environnement valide : **79/80**, dont **73 au sens strict** ; invalide :
  **1**. `[F]`
- Tâche invalide : `azure-samples__azure-search-openai-demo-3025` — la suite télécharge un fichier
  `tiktoken`, impossible hors ligne. `[R]`
- Six tâches valides au sens ajusté seulement : `astronomy-commons__lsdb-1349`,
  `destine-climate-dt__aqua-2768`, `geopython__pygeoapi-2338`, `mempalace__mempalace-1004`,
  `pdm-project__pdm-3759`, `tox-dev__tox-3904`. `[R]`
- Installation : `dev_easy` a tourné avec l'ancienne procédure, le final avec la nouvelle (seule
  `install`) ; les taux d'environnements valides ne sont pas directement comparables. `[F] [R]`

**Réserves**

- **A0** : 41 exécutions sur 79 s'arrêtent sur `ContextWindowExceededError` (contexte fixé à 32k).
  `[R]`
- **A1** : aucun patch sélectionné ; 22 tâches reproduites, **88 candidats** (2 tours de 2,
  **62 distincts**) ; « 44 candidats » ne comptait que le dernier tour. `[R] [C]`
- **Tests déjà en échec non déduits** (analyse exploratoire) : **7 candidats sur 2 tâches** rejetés
  seulement pour cela, et **aucun des 7 ne résout**. `[D]`
- **Ablation** : arrêtée avec **0 tâche terminée** ; aucun résultat (§ 6.2). `[P] [R] [F]`
- **Causes d'échec A1** (première cause) : non reproduit 42 ; patch faux 16 ; test faux 15 ;
  localisation ratée 6. `[F]`

**Durées** (secondes, médianes sur 79 tâches valides) : A0 **360 s**, A1 **130 s**, tâche entière
**637 s** (pull + harnais + A0 + A1 + évaluations). `[F]`

**Explication correcte (juge v2)** : mesurée sur les **21 paires** où A1 a reproduit et produit une
fiche `RootCause` (§ 8.5). Les notes moyennes sont proches de la référence (cause 2,81 contre 2,86 ;
emplacement 2,86 contre 2,86 ; preuves 2,14 contre 2,05 ; clarté 2,90 contre 2,90), les préférences
sont 4 / 4 / 13 égalités et le test de Wilcoxon est non informatif (p ≥ 0,5) : **aucune supériorité
démontrée**. Ce sous-ensemble est choisi par l'agent et n'est pas représentatif du final.

### 6.2 Ablation (30 premières tâches de `ablation.txt`) — non mesurée

L'ablation prévue portait sur les **30 premières tâches** de `ablation.txt` : A1 complet contre A1
avec localisation BM25 seule (`AUTODEBUG_LOC=bm25`). Elle a été **lancée le 26/11 à 01:48 et arrêtée
vers 01:55 pour raison de temps**, avec **0 tâche terminée** (la première image était encore en
téléchargement) : **aucun résultat d'ablation n'est disponible ni compté**. Avec **0 résolution sur
le final (0/79)**, elle n'aurait pas eu d'effet mesurable sur les résolutions. À la place, la
comparaison de localisation A1 contre BM25 seul est rapportée sur les **79 tâches valides du
final** : Acc@5 fichier **58 contre 57**, Acc@5 fonction **37 contre 34** (`[F]`). Cette comparaison
ne mesure pas l'effet de la localisation sur le reste du pipeline. `[P] [R] [F]`

Aucune comparaison entre `final` et `ablation` n'est faite : ensembles différents, fenêtres
différentes, aucune inférence absolue depuis l'ablation.

### 6.3 Sous-groupes et étiquettes

**Étiquetage T — terminé le 25 novembre 2026.** [`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl)
contient 140 lignes : 80 `final` et 60 `ablation`, intersection vide. Chaque ligne porte `ensemble`,
`source` (`SWE-rebench-leaderboard`), `nature`, `famille`, `etendue`, `justification`, `confiance`,
`version_prompt`, `date`, `passes` et `accord_inter_passes`. La passe est unique et manuelle
(`passes: "unique (manuelle)"`) ; le champ d'accord est « non mesuré (une seule passe ; pas de
deuxième passe LLM, pas de relecture humaine) ». Aucune étiquette n'a été communiquée à l'agent
évalué ni injectée dans son contexte.

| Ventilation des 140 étiquettes | Effectifs |
|---|---:|
| Nature | bug 109 ; fonctionnalité 31 |
| Famille | API mal utilisée 33 ; None ou vide 7 ; borne 3 ; condition 32 ; constante ou calcul 4 ; exception inattendue 1 ; flottants ou dates 3 ; gestion d'erreur 12 ; mauvaise valeur de retour 1 ; état mutable 12 ; texte/encodage/regex 14 ; types et conversions 18 ; **non classable 0** |
| Étendue | 1 ligne 1 ; 1 fonction 25 ; plusieurs fonctions 32 ; plusieurs fichiers 82 |
| Confiance | haute 124 ; moyenne 16 ; faible 0 |

[`eval/labels/echantillon_humain.md`](../../eval/labels/echantillon_humain.md) est le tirage
stratifié par ensemble et nature proposée, **graine 42**, 30 tâches par ensemble : `final`/bug 22,
`final`/fonctionnalité 8, `ablation`/bug 25, `ablation`/fonctionnalité 5. Il est **tiré mais non
relu** : le taux d'accord humain est « non mesuré », comme l'accord entre les deux passes LLM prévues.
Aucun cas `non classable` ne figurait dans l'échantillon.

SHA-256 consignés avant l'ouverture des résultats (aussi dans [`docs/F2_notes.md`](../F2_notes.md), § 6) :

| Fichier | SHA-256 |
|---|---|
| `eval/labels/labels.jsonl` | `f9731097c8b78f4b6e70465a74229a60bc936a34ecf25f7ca153695104f06486` |
| `eval/labels/echantillon_humain.md` | `5a9efad897b6e493abcd75d01b6e5f9ba4c66635132c7b4d7a7d975b898ac2b9` |
| `data/analysis/labels_final.json` (local, non versionné) | `07248242b4cad34f3717b50543195db30fb150288518e7b7ea877714a00553c0` |
| `data/analysis/labels_ablation.json` (local, non versionné) | `118314cac74d9f27210fa1a3fb162cbcc84154a3966a3111d6b6df0c994862a2` |

**Croisements descriptifs sur les 79 tâches valides.** Les tableaux ci-dessous joignent les 79
tâches valides de `eval/results/final.json` (`bd72e5b`), leurs 80 étiquettes
`eval/labels/labels.jsonl` (`fc980ca`) et les métadonnées mensuelles du leaderboard
(`data/raw/nebius__SWE-rebench-leaderboard/data/*.parquet`, copie locale non versionnée :
`created_at`, `patch`, `FAIL_TO_PASS`, `test_patch`). La tâche invalide
`azure-samples__azure-search-openai-demo-3025` est exclue. La taille du patch est le nombre de
lignes du patch de référence ; la médiane est **69 lignes**. Les 80 étiquettes portent toutes
`source: SWE-rebench-leaderboard` : ce champ ne crée donc aucun sous-groupe. Tous les croisements
sont **descriptifs** : aucun test n'est conduit, et les sous-groupes de moins de 10 tâches ne sont
pas concluants. A1 ne résout **aucune** tâche dans tous les sous-groupes (0/79 au total) ; la colonne
A0 rappelle les 3 résolutions.

**Nature**

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| bug | 58 | 0/58 | 2/58 (3 %) | 18/58 (31 %) | 43/58 (74 %) | 24/58 (41 %) |
| fonctionnalité | 21 | 0/21 | 1/21 (5 %) | 4/21 (19 %) | 15/21 (71 %) | 13/21 (62 %) |

**Famille** (10 familles représentées dans les 79 tâches valides)

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| API mal utilisée | 19 | 0/19 | 2/19 (11 %) | 7/19 (37 %) | 15/19 (79 %) | 11/19 (58 %) |
| condition | 19 | 0/19 | 1/19 (5 %) | 4/19 (21 %) | 14/19 (74 %) | 7/19 (37 %) |
| types et conversions | 11 | 0/11 | 0/11 | 3/11 (27 %) | 6/11 (55 %) | 4/11 (36 %) |
| gestion d'erreur | 8 | 0/8 | 0/8 | 1/8 (12 %) | 4/8 (50 %) | 3/8 (38 %) |
| texte/encodage/regex | 8 | 0/8 | 0/8 | 4/8 (50 %) | 7/8 (88 %) | 6/8 (75 %) |
| état mutable | 5 | 0/5 | 0/5 | 0/5 (0 %) | 4/5 (80 %) | 2/5 (40 %) |
| None ou vide | 4 | 0/4 | 0/4 | 0/4 (0 %) | 3/4 (75 %) | 2/4 (50 %) |
| constante ou calcul | 3 | 0/3 | 0/3 | 2/3 (67 %) | 3/3 (100 %) | 1/3 (33 %) |
| exception inattendue | 1 | 0/1 | 0/1 | 0/1 (0 %) | 1/1 (100 %) | 1/1 (100 %) |
| mauvaise valeur de retour | 1 | 0/1 | 0/1 | 1/1 (100 %) | 1/1 (100 %) | 0/1 (0 %) |

**Étendue**

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| plusieurs fichiers | 46 | 0/46 | 1/46 (2 %) | 13/46 (28 %) | 34/46 (74 %) | 20/46 (43 %) |
| plusieurs fonctions | 17 | 0/17 | 1/17 (6 %) | 5/17 (29 %) | 10/17 (59 %) | 7/17 (41 %) |
| 1 fonction | 15 | 0/15 | 1/15 (7 %) | 3/15 (20 %) | 13/15 (87 %) | 10/15 (67 %) |
| 1 ligne | 1 | 0/1 | 0/1 | 1/1 (100 %) | 1/1 (100 %) | 0/1 (0 %) |

**Mois de création de la tâche** (`created_at` du leaderboard)

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| 2026-03 | 33 | 0/33 | 2/33 (6 %) | 12/33 (36 %) | 23/33 (70 %) | 13/33 (39 %) |
| 2026-04 | 32 | 0/32 | 1/32 (3 %) | 8/32 (25 %) | 23/32 (72 %) | 15/32 (47 %) |
| 2026-05 | 14 | 0/14 | 0/14 (0 %) | 2/14 (14 %) | 12/14 (86 %) | 9/14 (64 %) |

**Taille du patch de référence**

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| 60+ lignes | 46 | 0/46 | 2/46 (4 %) | 14/46 (30 %) | 34/46 (74 %) | 25/46 (54 %) |
| 30-59 lignes | 30 | 0/30 | 1/30 (3 %) | 7/30 (23 %) | 22/30 (73 %) | 11/30 (37 %) |
| 10-29 lignes | 3 | 0/3 | 0/3 | 1/3 (33 %) | 2/3 (67 %) | 1/3 (33 %) |

**Nombre de `FAIL_TO_PASS`**

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 32 | 0/32 | 2/32 (6 %) | 9/32 (28 %) | 25/32 (78 %) | 14/32 (44 %) |
| 2-3 | 20 | 0/20 | 0/20 | 5/20 (25 %) | 15/20 (75 %) | 11/20 (55 %) |
| 4+ | 27 | 0/27 | 1/27 (4 %) | 8/27 (30 %) | 18/27 (67 %) | 12/27 (44 %) |

**Confiance de l'étiquette**

| Groupe | n | A1 résolu | A0 résolu | A1 reproduit | Acc@5 fichier | Acc@5 fonction |
|---|---:|---:|---:|---:|---:|---:|
| haute | 73 | 0/73 | 3/73 (4 %) | 22/73 (30 %) | 53/73 (73 %) | 34/73 (47 %) |
| moyenne | 6 | 0/6 | 0/6 | 0/6 (0 %) | 5/6 (83 %) | 3/6 (50 %) |

**Dépôts.** Les 79 tâches valides couvrent **59 dépôts** ; aucun dépôt ne dépasse **3 tâches**
(`sqlfluff/sqlfluff`, `tox-dev/tox`, `schemathesis/schemathesis`, `tobymao/sqlglot`,
`pandas-dev/pandas`, `koxudaxi/datamodel-code-generator`). Tous les croisements par dépôt sont donc
descriptifs et ne sont pas détaillés tâche par tâche.

**Présence d'un `test_patch`.** Les **79/79** tâches valides en ont un : ce champ ne permet aucun
sous-groupe.

**Lecture.** A1 reste à 0 résolution partout ; les 3 résolutions de A0 se concentrent sur des bugs
d'API mal utilisée ou de condition, et sur les mois 2026-03/04. La reproduction de A1 est plus
fréquente sur les bugs (31 %) que sur les fonctionnalités (19 %), et sur les patchs de 60+ lignes
(30 %) que sur 30-59 lignes (23 %), sans tendance nette selon le nombre de `FAIL_TO_PASS`
(25-30 %). L'Acc@5 fichier reste autour de 70-75 % dans presque tous les groupes ; l'Acc@5
fonction varie de 37 % (condition) à 75 % (texte/encodage/regex). Ces écarts ne sont pas testés :
effectifs faibles, comparaisons multiples et aucune hypothèse pré-enregistrée sur ces croisements.

---

## 7. Fine-tuning T3' — reproduction seule

### 7.1 Objectif

T3' spécialise **le composant reproduction seul** de l'agent : à partir de l'issue et du dépôt,
le modèle doit écrire **un unique test pytest** au format exact du nœud `reproduce` de l'agent
gelé, `{"file": "tests/test_repro_<nom>.py", "code": "<contenu>"}`. Le reste du pipeline
(localisation, explication, patchs) n'est ni modifié ni réentraîné. L'objectif est de mesurer si
un LoRA 2B approprié améliore ce composant par rapport au même 2B non entraîné, sur les mêmes
tâches et avec le même prompt, le même critère et le même nombre d'essais.

### 7.2 Sources et licences

| Élément | Licence | Rôle |
|---|---|---|
| SWE-smith-py (`SWE-bench/SWE-smith-py`) | MIT | 2 000 exemples d'entraînement cibles |
| SWE-rebench (`nebius/SWE-rebench`), split `test` | CC BY 4.0 | 1 000 exemples, dont la date de création est antérieure au 2026-03-02 |
| Qwen3.5-2B (`Qwen/Qwen3.5-2B`) | Apache 2.0 | base du fine-tuning et tokenizer |

Les licences ont été vérifiées via l'API Hugging Face et consignées dans `docs/F2_notes.md`,
section 7. Les dépendances CPU (`torch 2.5.1+cpu`, `transformers 4.51.3`, `peft 0.15.2`,
`accelerate 1.6.0`) ont été installées dans `.venv` local ; `pyproject.toml` et `uv.lock` n'ont
pas été modifiés.

### 7.3 Construction des données (FT2)

`training/audit_t3_sources.py` puis `training/build_t3_data.py` produisent 3 000 exemples :
2 796 entraînement et 204 validation. Par source : SWE-smith 1 886 + 114, SWE-rebench
910 + 90. Les 193 dépôts amont sont répartis en 174 dépôts d'entraînement et 19 de validation,
sans chevauchement ; 2 092 fonctions de test cibles distinctes, chaque cible apparaissant au
plus 3 fois.

L'entrée est le template exact `prompts/reproduce.md` avec `feedback = "(aucun)"`, l'issue, le
contexte des 3 premiers symboles BM25 de la version **avec le bug** (`exclude_tests=True`) et,
via `autodebug.context.reproduction_context`, les chemins d'import réels et 1 à 2 tests
existants du module. La sortie est le JSON attendu par le nœud `reproduce`. Un test est rejeté
s'il utilise une API privée, si sa syntaxe est invalide ou s'il fait moins de 5 ou plus de 60
lignes ; un prompt est rejeté à partir de 6 000 tokens (tokenizer Qwen3.5-2B). Empreintes :
`data/ft/t3_train.jsonl` =
`b10054ce892920f0db2d06faa3b2b6f266a1d88c5b162336a9f8c5e0e4e8587d` ;
`data/ft/t3_val.jsonl` =
`c6d6bbbe44c7a63039f81a30790b9d4f3f963a98560002fca18535692427ff22`.

### 7.4 Contrôles anti-fuite

`training/check_t3_data.py` importe en lecture seule les constructeurs de l'agent gelé et
reconstruit 10 prompts sur les commits bogués. Résultat global **OK**, rapport local
`data/ft/t3_checks.json` :

- fuite du test cible : **0 / 3 000** ; nom et corps normalisés absents de l'entrée, tests
  existants choisis hors `FAIL_TO_PASS` ;
- version avec le bug : **10 / 10** vérifiés (5 SWE-smith miroir figé, 5 SWE-rebench au
  `base_commit`) ;
- cibles : occurrence maximale **3**, **0** cible au-delà et **0** cible commune train/validation ;
- exclusions : **0** intersection avec les huit ensembles figés (582 dépôts exclus en amont) ;
- format : **5 / 5** entrées identiques octet pour octet à
  `autodebug.llm.load_prompt("reproduce", ...)` importé en lecture seule ;
- les tests cibles ne sont pas réexécutés : **non vérifié par exécution** (aucune mesure du
  taux auquel ils échouent sur le code bogué).

### 7.5 Hyperparamètres (FT3)

`training/train_lora_2b.py` : bf16, perte calculée sur la **sortie seulement**, LoRA `r = 16`,
`alpha = 32`, `dropout = 0.05`, `lr = 2e-4`, 2 époques, contexte 4 096 tokens (6 144 prévu : mémoire
GPU dépassée, `docs/analyse_prevue.md` § 6 ; 15 exemples retirés), batch effectif
16 (1 par appareil × 16 accumulation), gradient checkpointing, évaluation tous les demi-époques,
conservation du meilleur adaptateur. Commande GPU exacte et export GGUF en deux phases
(`convert_hf_to_gguf.py --outtype f16` puis `llama-quantize ... Q4_K_M`) sont documentés dans
`docs/F2_notes.md`, section 8.2. L'export GGUF réel et le chargement dans llama-server ont réussi
après l'entraînement (§ 7.8) ; aucune mesure de qualité sur GPU n'est faite ici.

#### 7.5.1 Déroulement et résultats d'entraînement

L'entraînement a duré **7 366,1 s** (environ 2 h 03, hors validations), sur **5 819 085 tokens**
à **790 tokens/s** ; pic de VRAM réservée **8,26 Go** (allouée 7,76 Go). Sources :
`eval/results/t3/train_report.json`, `eval/results/t3/pertes.jsonl`.

| Pas | Perte de validation | Perte d'entraînement |
|---:|---:|---:|
| 0 | 1,3385 | — |
| 87 (fin de la 1re demi-époque) | **1,0723** (meilleure) | 0,8245 |
| 174 (fin de l'époque 1) | 1,0926 | 0,6666 |

L'arrêt anticipé (patience 1, évalué à chaque demi-époque à partir de la fin de l'époque 1) a
interrompu l'entraînement au pas **174 sur 348 prévus**. Le meilleur adaptateur (pas 87) est celui
qui a été conservé, exporté et évalué. Lecture descriptive : la perte d'entraînement baisse encore
entre les pas 87 et 174 (0,82 → 0,67) alors que la perte de validation remonte (1,07 → 1,09) ;
avec 2 782 exemples seulement et `lr = 2e-4`, le modèle ajuste vite les données d'entraînement.
C'est une interprétation sur deux points de validation, pas une mesure de généralisation.

### 7.6 Protocole d'évaluation

`eval/t3_eval.py` évalue le composant reproduction **seul** :

- **Jeu** : `eval/sets/dev_easy.txt` (40 identifiants figés) moins la tâche dont l'environnement
  est invalide selon `eval/results/validation_harnais.json`, soit **39 tâches**. Aucun résultat
  de `final` n'est ouvert ; les champs interdits (`patch`, `test_patch`, `FAIL_TO_PASS`,
  `PASS_TO_PASS`) ne franchissent pas `autodebug.task_spec.agent_view`.
- **Même chaîne que l'agent gelé** : prompt, contrainte d'API publique, critère v2, trois essais et
  retour d'erreur viennent de `RealSteps.reproduce`, importé en lecture seule. Le contexte est
  « repro », celui des exemples d'entraînement ; l'agent gelé (`secours,fenetres`) ne l'active
  pas.
- **Seul l'auteur du test change** (2B, 2B + LoRA fusionné, 9B). Le juge est toujours le 9B, en
  seconde passe : un rejet du juge est un échec, sans nouvel essai (écart,
  `docs/analyse_prevue.md` § 6). Les taux ne sont pas ceux de l'agent.
- **Réglages communs** : température 0, contexte 32768, 1500 tokens de sortie,
  `enable_thinking: false`, Q4_K_M, mêmes options de llama-server ; base et LoRA convertis des
  mêmes poids d'origine.
- **Commandes** : `python -m eval.t3_eval generer`, puis `python -m eval.t3_eval juger`. Les trois
  modèles passent tâche par tâche (une seule récupération d'image).
- **Sortie et reprise** : `data/t3_eval/<modele>/generations.jsonl` (tests, sorties pytest) puis
  `resultats.jsonl` (verdicts). Une tâche déjà présente est sautée. Une erreur d'infrastructure est
  retentée une fois puis retirée pour les trois modèles.
- **Test à blanc** : `python -m eval.t3_eval --dry-run` joue deux dépôts jouets
  (`bug_pagination`, `bug_none_name`) avec un faux client LLM et un bac à sable local, sans
  GPU, Podman ni llama-server. Aucune tâche de `dev_easy` n'est exécutée dans ce brouillon.
- **Agrégation** : `eval/t3_stats.py` calcule les taux avec IC 95 % de Wilson et le test de
  McNemar exact bilatéral apparié ; il écrit `data/t3_eval/t3_stats.json` et un tableau
  Markdown `data/t3_eval/t3_stats.md` destiné au rapport.

### 7.7 Règle de succès (écrite avant mesure)

Le critère principal est le **taux de reproduction** (test validé selon le critère v2 et juge
cohérent) sur les 39 tâches appariées. Le 9B sert de référence descriptive et n'entre pas dans
la règle.

Règle du chef de projet, écrite avant la mesure : **T3' est un succès si `taux(2b-lora) >
taux(2b)`**, le test de McNemar exact bilatéral étant rapporté sur les tâches appariées. Une
différence non significative est dite telle, et les intervalles de Wilson ne sont pas lus comme une
preuve d'équivalence. Le nombre de tâches sans verdict est indiqué à côté des taux.

### 7.8 Résultats

Les **39 tâches** appariées ont été évaluées pour les trois modèles (39/39 générations, aucune erreur
d'infrastructure ; reprise `f26c857`). Le juge est le **9B** pour les trois, en seconde passe : un
rejet du juge est un échec, sans nouvel essai. Les taux ci-dessous ne sont donc pas ceux de l'agent.

| Modèle | Tâches | Passent v2 avant juge | Réussites | Taux | IC 95 % (Wilson) |
|---|---:|---:|---:|---:|---|
| 2B base | 39 | 15 | 6 | 15,4 % | [7,3 ; 29,7 %] |
| 2B + LoRA | 39 | 8 | 5 | 12,8 % | [5,6 ; 26,7 %] |
| 9B (référence) | 39 | 24 | 17 | 43,6 % | [29,3 ; 59,0 %] |

Le 9B est une **référence descriptive**, exclue de la règle de succès. Source :
`eval/results/t3/t3_stats.md` et `eval/results/t3/t3_stats.json`, commit `b81fccc` sur
`origin/f-agent`.

**McNemar exact bilatéral, 2B base contre 2B + LoRA, sur les tâches appariées** : 39 paires ;
2B base réussi / LoRA échoué : **3** ; 2B base échoué / LoRA réussi : **2** ; p exact bilatéral :
**1,0000**.

**Décision selon la règle de la section 7.7** : la règle **n'est pas remplie**. Le taux du 2B + LoRA
(5/39 = 12,8 %) n'est pas supérieur à celui du 2B de base (6/39 = 15,4 %) ; le test de McNemar ne
montre aucune différence détectable (3 paires contre 2, p = 1,0000) et les intervalles de Wilson se
recouvrent largement. C'est un **résultat négatif** : l'hypothèse d'un gain du LoRA sur la
reproduction seule n'est pas soutenue par ces 39 tâches. On ne conclut pas non plus à une
équivalence : l'échantillon est petit, le critère est binaire et les IC sont larges.

#### 7.8.1 Analyse de l'échec (exploratoire)

Source : [`eval/results/t3/analyse_echec.md`](../../eval/results/t3/analyse_echec.md), commit
`41389c9`, script `eval/t3_analyse_echec.py` (lecture seule, CPU ; sortie
`data/t3_eval/analyse_echec.json`). Cette analyse a été écrite **après** la lecture du résultat ;
elle est **exploratoire** et ne change ni la règle de la section 7.7 ni le résultat négatif
ci-dessus.

**Issue par tâche (39 tâches par modèle).** Une tâche est classée par son issue : réussite, rejet
par le juge 9B, sinon par la cause du dernier essai.

| Issue | 2B base | 2B + LoRA | 9B |
|---|---:|---:|---:|
| Réussite (v2 puis juge) | 6 | 5 | 17 |
| Rejet par le juge 9B (le test passait v2) | 9 | 3 | 7 |
| Réponse mal formée (JSON coupé, aucun test collecté) | 17 | 13 | 1 |
| Erreur d'import ou de syntaxe | 1 | 3 | 4 |
| API privée (refusée par la règle de l'agent) | 4 | 4 | 7 |
| Test qui passe sur le code bogué | 0 | 2 | 3 |
| Test qui échoue pour une autre raison | 2 | 9 | 0 |

**Constats.**

- **Réponses coupées.** Toutes les réponses invalides s'arrêtent à la limite de **1 500 tokens**
  (2B : 153 appels sur 196 ; LoRA : 120 sur 183 ; 9B : 6 sur 78). La plupart **bouclent** : la fin
  répète le même segment (2B : 139 sur 153 ; LoRA : 105 sur 120 ; 9B : 6 sur 6), et le JSON n'est
  jamais fermé. C'est la première cause d'échec des deux 2B ; le LoRA ne la supprime pas.
- **Le LoRA échoue autrement.** Il produit des sorties valides plus courtes (médiane **117 tokens**,
  contre **289** pour la base) et moins de tests qui passent v2 (**8** contre **15**). Ses tests
  échouent surtout pour des raisons propres au test : fixture absente (13 essais), `ImportError`
  (12), `NameError` (8).
- **Fixtures héritées de l'entraînement.** Dans les données d'entraînement, **947 tests attendus
  sur 2 796 (34 %)** sont des fonctions avec arguments (fixtures du dépôt d'origine, `conftest.py`),
  et aucun ne définit lui-même sa fixture ni un `parametrize`. Le LoRA reproduit ce motif dans
  **22 de ses 63 sorties valides (35 %)**, contre 1 sur 43 pour la base et 1 sur 72 pour le 9B.
  Hors de leur dépôt, ces arguments font échouer le test (« fixture not found »). Lien plausible,
  non démontré.
- **Prompts plus longs qu'à l'entraînement.** L'entraînement s'est fait sur **4 096 tokens au plus**
  (prompt + réponse) ; environ **un tiers** des appels des 2B dépasse 4 096 tokens de prompt
  (2B : 68/196, 35 % ; LoRA : 57/183, 31 % ; 9B : 10/78, 13 %). Les 2B relancent davantage, et
  chaque relance ajoute le retour d'erreur au prompt.
- **Écart de domaine.** **Deux tiers de l'entraînement** viennent de bugs synthétiques (SWE-smith :
  1 886/2 796, 67 %) ; l'évaluation ne porte que sur des bugs réels (SWE-rebench : 39/39, 100 %).
  La perte de validation par source n'est pas mesurée : `pertes.jsonl` et `train_report.json` ne
  donnent que la perte globale (1,339 au départ, 1,072 au meilleur point, pas 87 ; arrêt anticipé
  au pas 174 sur 348).
- **Juge.** Parmi les tests qui passent v2, le juge 9B en rejette **9 sur 15** pour la base, **3 sur
  8** pour le LoRA et **7 sur 24** pour le 9B.

Deux exemples sont détaillés dans la source : `Lucas-C__pre-commit-hooks-98` (le 2B passe v2 mais
est rejeté par le juge ; le LoRA produit trois réponses coupées ; le 9B réussit au premier essai)
et `macbre__sql-metadata-387` (la base et le 9B réussissent ; le LoRA échoue sur une fixture
`query` absente).

**Limites.** Analyse a posteriori : les catégories sont définies dans le script et ne faisaient pas
partie du protocole ; 39 tâches par modèle, petits comptes, aucun test ; une tâche est classée par
son dernier essai ; les liens proposés (troncature et boucles, fixtures apprises, prompts plus
longs, domaine synthétique) sont des hypothèses compatibles avec les fichiers, pas des causes
démontrées. Aucune nouvelle génération n'a été faite.

#### 7.8.2 Pistes d'amélioration (non testées)

Tirées des constats de § 7.8.1 ; ce sont des hypothèses à évaluer sur un **nouvel** ensemble, pas
sur les 39 tâches déjà lues.

1. **Arrêter les boucles** : pénalité de répétition ou arrêt sur segment répété, et contrôle de la
   fermeture du JSON ; c'est la première cause d'échec des deux 2B (17 et 13 tâches mal formées
   sur 39).
2. **Nettoyer les cibles d'entraînement** : retirer ou réécrire les 947 tests à arguments de
   fixture (34 %), ou inclure la fixture dans la cible, pour ne pas apprendre un motif qui échoue
   hors du dépôt d'origine.
3. **Aligner les longueurs** : entraîner sur des contextes plus longs que 4 096 tokens, ou couper
   les prompts de l'évaluation à la même borne (35 % des appels du 2B la dépassent).
4. **Rapprocher le domaine** : plus de bugs réels (SWE-rebench) que synthétiques (67 % SWE-smith
   aujourd'hui), et mesurer la perte de validation par source.
5. **Entraîner sur les relances** : des exemples avec le retour d'erreur de l'essai précédent,
   puisque l'évaluation relance jusqu'à 3 fois avec ce retour.

Le 9B fait 17/39 sans ajustement : la capacité du modèle reste le facteur principal (§ 10).

**Export et environnement GPU** : l'export GGUF Q4_K_M a réussi sur le meilleur adaptateur
(pas 87) — **1 285 207 680 octets**, SHA-256 tronqué `b22f43a19699b8dc` ; le 2B de base a suivi
la même chaîne sans adaptateur (`18775d8c64b57371`). llama-server a chargé les deux modèles le
26/11 à 06:24 avec les options de l'évaluation. Aucune mesure de qualité GPU supplémentaire.
Source : `eval/results/t3/export.json`.

---

## 8. Protocole d'évaluation des explications

Objectif : comparer en aveugle la fiche RootCause de A1 avec celle de la version de référence
(même modèle, **un seul appel**, entrée = issue + top 5 des fonctions fourni par la localisation,
**sans preuves d'exécution**). Les explications de référence ont été produites dans
`eval/results/baseline_explain/` (**79/80**) ; les résultats de la comparaison sont en § 8.5.

### 8.1 Construction des paires

`build_kit.py` joint les rapports A1 (`a1.cause`, `a1.candidats`) et les explications de référence,
récupère l'issue et le patch de référence via `eval.swe_harness.load_task`, tire l'ordre A/B avec la
graine 42 et refuse toute fiche contenant un marqueur de provenance. Il écrit `paires.jsonl`, un
`mapping.json` **séparé** (jamais joint aux fiches ni aux CSV), une page HTML par tâche et un
manifeste avec empreintes. Les deux fiches ont exactement les mêmes champs et la même mise en forme.

### 8.2 Grille et feuille d'annotation

Quatre critères notés de 1 à 5 — cause correcte, emplacement correct, preuves vérifiables et
pertinentes, clarté — plus une préférence globale A / B / égalité. La grille est ancrée sur le patch
de référence, ouvert à l'annotateur seulement : il ne doit voir ni `test_patch`, ni `FAIL_TO_PASS`
/ `PASS_TO_PASS`, ni résultat de run. L'absence de preuves d'exécution n'est pas pénalisée (la
référence en est également privée). La feuille `annoter.html` est autonome, hors ligne, sauvegarde
localement et exporte un CSV par fiche.

### 8.3 Scoring

`score.py` désanonymise via `mapping.json` puis calcule : moyennes par source et par critère avec
IC 95 % bootstrap (graine 42, 2 000 rééchantillonnages), test de Wilcoxon apparié bilatéral sur
`A1 − référence` (exact jusqu'à 20 différences, approximation normale au-delà), kappa de Cohen
pondéré (poids quadratiques) entre annotateurs, préférence globale désanonymisée, et kappa
humain / juge. Les 21 paires ont été notées par **deux annotateurs LLM** : le juge `gpt-oss-20b`
(analyse principale, 21 annotations) et un second annotateur (`claude_annotateur2`, 21 annotations,
`7f45d31`). L'accord inter-annotateurs est donc mesuré ; **aucun annotateur humain** n'a participé,
donc l'accord humain / juge reste **non mesuré**. Les comparaisons par critère ne sont pas corrigées
pour la multiplicité et restent descriptives.

**Limites.**

- « Le top 5 donné à la version de référence est classé en partie avec l'exécution (SBFL) ; la
  comparaison mesure seulement l'apport des preuves d'exécution DANS le prompt d'explication, et
  sous-estime probablement l'apport total du système. »
- Depuis le 25/11/2026, le juge LLM reçoit lui aussi le patch de référence, pour une notation
  après coup (écart au protocole : [`docs/analyse_prevue.md`](../analyse_prevue.md) § 6) ; il ne
  sait pas quel système a produit quelle fiche.

### 8.4 État du test

Test fonctionnel sur `dev_easy` uniquement : 14 rapports avec fiche A1 appariés à des explications
de référence **factices** générées par `selftest.py`, deux annotateurs factices et un juge factice.
La chaîne complète passe (déterminisme graine 42, anonymisation, pages hors ligne, export CSV,
désanonymisation, IC, Wilcoxon, kappas). Ces notes sont synthétiques et ne sont pas reprises comme
mesures. Le kit a ensuite été lancé sur `final` avec les explications de référence réelles ; les
résultats sont en § 8.5. Les étiquettes T ne sont ni transmises à l'agent ni injectées dans le kit.

Code et protocole : [`eval/explain_eval/`](../../eval/explain_eval/),
[`grille.md`](../../eval/explain_eval/grille.md),
[`annoter.html`](../../eval/explain_eval/annoter.html),
[`README.md`](../../eval/explain_eval/README.md).

### 8.5 Résultats sur `final` (21 paires)

La version de référence a produit **79 explications sur 80** ; la tâche
`azure-samples__azure-search-openai-demo-3025` est ignorée (aucun candidat, ni A1 ni BM25). A1
n'explique que lorsqu'il a reproduit et produit une fiche `RootCause` : **21 paires** seulement
sont comparables, sur les 79 tâches valides. Ce sous-ensemble est **choisi par l'agent**, donc non
représentatif du final ; il ne dit rien des 59 autres tâches. Sources :
`eval/results/explain/score/score.md` et `score.json` (juge seul, `8b4c9a8`),
`eval/results/explain/score_2annot/score.md` et `score.json` (deux annotateurs, `071c653`),
`notes_annotateur2_claude.csv` (`7f45d31`), `manifeste.json` ; synthèse `e0be7f1`. Explications de
référence `a322b22`.

**Analyse principale : notes du juge `gpt-oss-20b` (21 annotations)**

| Critère | A1 : moyenne [IC 95 %] | Référence : moyenne [IC 95 %] | Wilcoxon : n | p |
|---|---|---:|---:|---:|
| Cause correcte | 2,8095 [2,1417 ; 3,5238] | 2,8571 [2,1905 ; 3,5714] | 3 | 1,0 |
| Emplacement correct | 2,8571 [2,1429 ; 3,5250] | 2,8571 [2,1429 ; 3,5250] | 0 | non mesuré |
| Preuves vérifiables | 2,1429 [1,6190 ; 2,7143] | 2,0476 [1,5714 ; 2,5714] | 4 | 0,5 |
| Clarté | 2,9048 [2,3810 ; 3,3810] | 2,9048 [2,3810 ; 3,4286] | 3 | 1,0 |

**Préférence globale** : A1 **4**, référence **4**, égalité **13**.

Le test de Wilcoxon porte sur `A1 − référence` et n'est conduit que sur les différences non nulles :
**3, 0, 4 et 3** paires selon le critère. Il est **non informatif** (p ≥ 0,5 ; emplacement non
mesuré) : un p élevé n'établit pas une égalité. Les notes des deux sources sont presque identiques
(écarts ≤ 0,10 point sur cause, emplacement et clarté ; +0,10 pour A1 sur les preuves), avec des IC
larges. Conclusion descriptive : **aucune supériorité démontrée** de l'une des deux explications
sur ce sous-ensemble de 21 tâches.

**Robustesse : second annotateur LLM (21 annotations de plus).** Un second annotateur
(`claude_annotateur2`) a noté les mêmes 21 paires à l'aveugle. Les notes agrégées sur les deux
annotateurs (42 annotations) sont :

| Critère | A1 : moyenne [IC 95 %] | Référence : moyenne [IC 95 %] | Wilcoxon : n | p |
|---|---|---|---:|---:|
| Cause correcte | 2,8810 [2,3810 ; 3,3815] | 2,8095 [2,3333 ; 3,2857] | 6 | 0,9062 |
| Emplacement correct | 2,7857 [2,2381 ; 3,3810] | 2,8333 [2,2857 ; 3,4048] | 1 | 1,0 |
| Preuves vérifiables | 2,3095 [1,9286 ; 2,7381] | 2,1905 [1,8810 ; 2,5238] | 9 | 0,3633 |
| Clarté | 3,1667 [2,8333 ; 3,5000] | 3,0952 [2,7857 ; 3,4048] | 11 | 1,0 |

**Accord inter-annotateurs (kappa pondéré, 21 tâches par source) :**

| Critère | A1 | Référence | Moyenne |
|---|---:|---:|---:|
| Cause correcte | 0,3414 | 0,2734 | 0,3074 |
| Emplacement correct | 0,6273 | 0,5723 | 0,5998 |
| Preuves vérifiables | 0,3080 | 0,0735 | 0,1908 |
| Clarté | 0,2936 | 0,1139 | 0,2038 |

L'accord est **faible à modéré** selon le critère ; il est meilleur sur l'emplacement (0,60) que
sur les preuves (0,19) et la clarté (0,20). Le champ `paires` de `score.py` vaut 1 : il compte la
paire d'annotateurs, pas les tâches ; chaque kappa porte bien sur 21 tâches, séparément pour A1 et
la référence.

**Préférences.** Chacun des deux annotateurs donne **4 A1 / 4 référence / 13 égalités**, soit
**8 / 8 / 26** sur les 42 annotations (`score_2annot/score.md`). Ils sont
d'accord sur **13/21** paires (les 13 égalités) ; les 8 désaccords opposent toujours une égalité à
une préférence, jamais A1 à référence. Kappa non pondéré sur la préférence : **0,30** (accord
observé 0,619 ; attendu 0,456).

La conclusion ne change pas : les notes restent proches, les tests de Wilcoxon sont **non
informatifs** (p ≥ 0,36 ; emplacement n = 1) et **aucune supériorité n'est démontrée**. Le second
annotateur est un LLM, pas un humain ; son aveuglement est imparfait (une entrée du mapping avait
été vue plus tôt, `e0be7f1`).

**Accord humain : non mesuré.** Les deux annotateurs sont des LLM ; aucun humain n'a noté les
paires (`docs/analyse_prevue.md` § 6, « deuxième annotateur = Claude », `071c653`). Si les 21 paires sont annotées par un humain, le kappa pondéré et l'accord avec
le juge pourront être calculés sans changer le kit.

**Écarts et limites.**

- **Réglage du serveur du juge** (écart daté du 09/12/2026, fixé avant toute note) : le GGUF
  `gpt-oss-20b` MXFP4 (12 Go) ne tient pas dans 8 Go de VRAM ; llama-server a été lancé avec
  `-ngl 99 -ncmoe 10` (experts de 10 couches sur CPU), contexte **20 480**, **un seul slot**
  (`-np 1`), `--flash-attn on`, cache KV `q8_0`. Essai : 7,6 Go de VRAM, invite de 6 263 tokens
  traitée en 23 s. Prompt, température 0, graine 42 et coupes sont inchangés
  (`docs/analyse_prevue.md` § 6, commit `461efb4`).
- Depuis le 25/11/2026, le juge reçoit le **patch de référence** pour noter cause et emplacement ;
  il lit `paires.jsonl` seulement, jamais `mapping.json`, et ignore quel système a produit la fiche.
- La comparaison porte sur **21 tâches** seulement, choisies par la capacité de A1 à reproduire :
  effectif faible, tests appariés peu puissants, résultats descriptifs pour ce sous-ensemble.

---

## 9. Limites et menaces

1. **Tailles d'échantillon** : `final` = 80, ablation prévue = 30 (non mesurée, au lieu de 60 dans
   le plan initial), `synth60` = 15, jouets = 27. Les IC sont larges ; les sous-groupes fins ne sont
   pas concluants.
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
7. **Étiquettes T** : une seule passe manuelle déterministe remplace le LLM local en deux passes ;
   l'accord inter-passes et l'accord humain sont « non mesurés » (échantillon tiré mais non relu),
   et la règle de relecture à plus de 10 % d'erreur n'a pas été déclenchée. Les étiquettes peuvent
   donc contenir des erreurs non détectées. Les familles et l'étendue décrivent le patch, pas sa
   difficulté.
8. **Anti-fuite** : elle est testée pour A1, mais repose sur la séparation des processus et sur la
   liste des champs exposés ; une fuite par les prompts ou par un journal n'est pas mesurée ici.
9. **Matériel et outils** : une seule machine Windows, un seul GPU 8 Go, Podman rootful. Les temps
   ne sont pas transposables à un autre poste. La recherche dense (Qwen3-Embedding-0.6B) n'est pas
   implémentée ; le LoRA T3' est entraîné et évalué, avec un résultat négatif sur 39 tâches
   (5/39 contre 6/39, p = 1,0000), sans conclusion d'équivalence.
10. **Ce qui n'est pas mesuré** : coût en jetons consolidé, qualité des explications au-delà du juge
    v2, accord humain / juge, robustesse à des issues non anglophones, et généralisation à des
    dépôts hors Python. Les croisements par dépôt restent descriptifs (59 dépôts, 3 tâches au plus
    par dépôt).
11. **Ablation non mesurée** : l'ablation réduite (30 tâches, A1 complet contre BM25 seul) a été
    arrêtée le 26/11 avec **0 tâche terminée** ; aucun effet de la localisation sur les résolutions
    n'est donc mesuré. La comparaison A1 / BM25 seul sur les **79 tâches valides du final** (Acc@5
    fichier **58 contre 57**, fonction **37 contre 34**) est descriptive et ne remplace pas
    l'ablation. `[P] [R] [F]`
12. **T3' et explications** : T3' porte sur **39 tâches** binaires ; l'absence de différence
    significative n'établit pas une équivalence, et l'analyse exploratoire de l'échec (§ 7.8.1) ne
    change pas ce constat. Les explications portent sur **21 paires** choisies par la capacité de
    A1 à reproduire, avec **deux annotateurs LLM** : l'accord inter-annotateurs est mesuré (kappa
    0,19 à 0,60 selon le critère), mais aucun humain n'a participé ; l'accord humain n'est pas
    mesuré et les comparaisons par critère ne sont pas corrigées pour la multiplicité.

---

## 10. Conclusion et prochaines étapes

### 10.0 Fil rouge : la capacité du modèle local est le facteur limitant

Les étapes qui demandent surtout de **retrouver** fonctionnent en partie. Celles qui demandent
au modèle de **raisonner et d'écrire du code juste** échouent. Les chiffres viennent des sections
citées.

- **Ce qui fonctionne en partie.** La localisation trouve le bon fichier dans le top 5 pour
  **58/79** tâches du final (73 %) et la bonne fonction pour **37/79** (47 %) (§ 6.1). BM25 seul
  fait presque aussi bien (57 et 34), et sur `loc200` un simple pré-traitement lexical compte plus
  que des embeddings statiques (§ 5.7). La reproduction réussit sur **22/79** tâches (28 %)
  (§ 6.1).
- **Ce qui bloque : produire un correctif.** Les 22 reproductions donnent **88 candidats**, mais
  **aucun ne résout** la tâche (A1 0/79). L'agent libre A0, avec le même 9B, résout 3/79 (§ 6.1).
- **Ce qui bloque : expliquer.** Sur 21 paires, l'explication de A1, nourrie par l'exécution, n'est
  pas jugée meilleure que celle produite sans exécution. Les notes de cause restent sous 3/5 (§ 8.5).
- **Ce qui bloque : ajuster un petit modèle.** Le 2B, même avec LoRA, réussit **5 à 6** tâches de
  reproduction sur 39, contre **17/39** pour le 9B ; ses réponses partent en boucle jusqu'à la
  limite de tokens (§ 7.8, § 7.8.1). Le fine-tuning ne compense pas l'écart de capacité.

Le facteur limitant est donc la capacité du modèle servi sur une machine de 8 Go de VRAM, plus que
l'outillage autour : l'index, le bac à sable et le protocole sont validés (§ 5.2, § 4).

### 10.1 Ce qui est établi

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
- Sur les 400 paires minées, 399 sont mesurées : Acc@1 0,5915 [0,5439 ; 0,6391], Acc@5 0,8221
  [0,7845 ; 0,8571], MRR 0,6914 [0,6542 ; 0,7289] en v1 ; v4 est équivalent (McNemar p = 1,0000
  pour Acc@1 et Acc@5). Une paire est exclue pour dépôt introuvable.
- Sur `final` (80/80 terminées), A1 résout **0/79** (0 %, Wilson 0 ; 5 %) et A0 **3/79** (4 %,
  Wilson 1 ; 11 %) ; McNemar exact 3 / 0, p = 0,25. A1 reproduit **22/79** (28 %) et sa
  localisation Acc@5 est fichier **58/79** contre BM25 **57/79**, fonction **37/79** contre
  **34/79**. Le résultat est négatif et la comparaison A0/A1 reste à sensibilité limitée.
- T3' (reproduction seule, 39 tâches appariées) : 2B + LoRA **5/39** (12,8 %) contre 2B base
  **6/39** (15,4 %), McNemar 3 / 2, p = **1,0000** ; le 9B donne 17/39 (43,6 %), à titre
  descriptif. La règle pré-enregistrée n'est pas remplie : **résultat négatif**, sans conclusion
  d'équivalence. L'analyse exploratoire de l'échec (§ 7.8.1) est publiée : réponses coupées en
  boucle (2B : 153/196 appels ; LoRA : 120/183), fixtures apprises (22/63 sorties valides du LoRA
  contre 1/43 pour la base), un tiers des prompts des 2B au-delà de 4 096 tokens.
- Explications (21 paires, deux annotateurs LLM) : notes moyennes proches de la référence
  (cause 2,81 contre 2,86 ; emplacement 2,86 contre 2,86 ; preuves 2,14 contre 2,05 ; clarté 2,90
  contre 2,90), préférences 4 / 4 / 13 égalités chez chacun ; accord inter-annotateurs kappa 0,19 à
  0,60 ; Wilcoxon non informatif (p ≥ 0,5). Aucune supériorité démontrée ; l'accord humain reste
  non mesuré.
- Les 140 étiquettes T sont figées et hashées ; l'échantillon stratifié de 60 tâches est tiré mais
  non relu, et les accords inter-passes / humain restent « non mesurés ».
- Pré-traitement et embeddings (exploratoire, `loc200`, 199 tâches) : sans les mots vides, Acc@5
  fichier 0,794 contre 0,744 pour BM25 v4 (McNemar 15 / 5, p = 0,041, non corrigé) ; Word2Vec,
  FastText et GloVe en moyenne TF-IDF : 0,51 à 0,52 (§ 5.7).

### 10.2 Ce qui n'est pas encore établi

- Le taux de résolution sur de vrais bugs : A1 est à **0/79** sur `final`, A0 à **3/79**, avec des
  IC larges et 41 exécutions de A0 tronquées par le contexte 32k. Aucune supériorité de l'un ou
  l'autre système n'est établie.
- L'effet des corrections F3 sur `dev_easy` : la file d'attente continue n'a pas fini ; les
  chiffres intermédiaires de l'agent ne sont pas publiables (les résultats T3' sont un autre
  dispositif, § 7).
- L'ablation réduite (30 tâches) n'est **pas mesurée** : arrêtée le 26/11 avec **0 tâche terminée**,
  aucun effet de la localisation sur les résolutions n'est établi ; la comparaison A1 / BM25 seul
  sur les 79 tâches du final (fichier 58 contre 57, fonction 37 contre 34) est descriptive.
- T3' : le résultat négatif sur 39 tâches n'établit pas une équivalence entre 2B base et 2B + LoRA ;
  l'analyse exploratoire de l'échec est publiée (§ 7.8.1), mais ses causes restent des hypothèses
  compatibles avec les fichiers, pas des mécanismes démontrés.
- Les explications : le sous-ensemble de 21 paires est choisi par la capacité de A1 à reproduire ;
  les deux annotateurs sont des LLM (juge et Claude), avec un aveuglement imparfait pour le second ;
  l'accord humain n'est pas mesuré (§ 8.5).
- La fiabilité des étiquettes T : une seule passe manuelle, sans relecture de l'échantillon ; les
  accords inter-passes et humain ne sont pas mesurés.

### 10.3 Prochaines étapes

1. Conserver l'analyse exploratoire de l'échec T3' telle quelle, sans changer la règle ni le
   résultat négatif ; l'ablation reste arrêtée (0 tâche, écart documenté en § 4.3 et § 6.2).
2. Faire relire les 21 paires d'explications par un annotateur humain, puis calculer le kappa
   pondéré et l'accord avec le juge ; le kit n'a pas à être modifié. Le second annotateur LLM
   (`claude_annotateur2`) fournit déjà un accord inter-annotateurs de 0,19 à 0,60.
3. Décider, sur ces chiffres seulement, de la suite : consolidation du pipeline, recherche dense,
   ou arrêt de l'axe « agent » au profit de la localisation.
4. Si un nouvel entraînement T3' est tenté, suivre les pistes de § 7.8.2 (boucles, fixtures,
   longueurs, domaine, relances), augmenter les données et réduire le taux d'apprentissage avant
   de relancer une évaluation appariée ; ne pas réutiliser les 39 tâches comme jeu de sélection.
5. Évaluer le retrait des mots vides dans la localisation sur un ensemble neuf (pas sur `loc200`,
   déjà lu) ; une recherche dense utile demanderait des embeddings contextuels de code, pas une
   moyenne de vecteurs statiques (§ 5.7).

### 10.4 État des livrables de cette session

| Livrable | État | Emplacement |
|---|---|---|
| Rapport de projet | rédigé et assemblé ; final, T3', analyse exploratoire de l'échec, explications et complément NLP inclus ; aucune case à compléter (accord humain : non mesuré) | [`docs/rapport/rapport.md`](rapport.md) |
| Complément NLP (pré-traitement, embeddings) | exploratoire, terminé sur `loc200` (199 tâches) | [`eval/results/nlp_complement/rapport.md`](../../eval/results/nlp_complement/rapport.md) |
| Mesure de localisation sur 400 paires | terminée : 399 mesurées, 1 exclue ; `ruff` passe | [`eval/loc_pairs.py`](../../eval/loc_pairs.py), [`eval/results/loc_pairs/loc_pairs.json`](../../eval/results/loc_pairs/loc_pairs.json) |
| Étiquettes `final` / `ablation` | terminées : 140 étiquettes, 80 / 60 ; échantillon tiré non relu | [`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl), [`eval/labels/echantillon_humain.md`](../../eval/labels/echantillon_humain.md) |
| Kit d'évaluation des explications (E) | lancé sur `final` : 21 paires, deux annotateurs LLM (juge `gpt-oss-20b` et Claude) ; accord humain non mesuré | [`eval/explain_eval/`](../../eval/explain_eval/), [`eval/results/explain/score_2annot/score.md`](../../eval/results/explain/score_2annot/score.md) |
| T3' — reproduction seule | entraîné et évalué sur 39 tâches : résultat négatif (5/39 contre 6/39, p = 1,0000) ; analyse exploratoire de l'échec publiée | [`docs/rapport/t3_section.md`](t3_section.md), [`eval/results/t3/t3_stats.md`](../../eval/results/t3/t3_stats.md), [`analyse_echec.md`](../../eval/results/t3/analyse_echec.md) |
| Ensembles figés | inchangés, 8 SHA-256 revérifiés | [`eval/sets/`](../../eval/sets/) |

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
- [`eval/results/loc_pairs/loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md) — rapport L,
  avec le détail des 399 paires et de l'exclusion.
- [`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl) — 140 étiquettes T figées.
- [`eval/labels/echantillon_humain.md`](../../eval/labels/echantillon_humain.md) — échantillon
  stratifié, graine 42, non relu.
- [`eval/explain_eval/README.md`](../../eval/explain_eval/README.md) — kit E, grille, feuille
  d'annotation et scoring ; test fonctionnel sur `dev_easy`, aucune mesure publiée.
