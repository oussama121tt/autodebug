# Rapport de projet — autodebug

**Agent de débogage autonome pour Python, 100 % local**

Date : 25 novembre 2026. Branche : `f-analyse`. Périmètre : rapport, mesure de localisation sur les
400 paires minées et étiquetage de `final` / `ablation`. Les résultats du final sont rapportés dans
`sections_resultats.md` ; l'ablation n'a pas été complétée (arrêtée le 26/11 avec 0 tâche terminée,
§ 4.3 et § 6.2).

Convention de lecture : un chiffre est toujours accompagné de sa source et de son effectif. Ce qui
n'a pas été mesuré est écrit « non mesuré », jamais estimé. Les ensembles de `eval/sets/` sont figés :
leurs huit SHA-256 ont été revérifiés le 25 novembre 2026 avant la clôture.

### Résumé de cette session (R / L / T)

- **R** — le rapport rassemble les résultats déjà mesurés et leurs sources ; aucune valeur n'est
  inventée pour les passes encore en attente. Voir les sections 5 à 9.
- **L** — mesure terminée sur 399 des 400 paires minées (1 dépôt introuvable, exclu) : v1 et v4
  sont équivalents en Acc@1, Acc@5 et MRR. Voir la section 5.1 et
  [`eval/results/loc_pairs/loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md).
- **T** — 140 étiquettes figées après confirmation du tag `gel-agent` : 80 `final`, 60 `ablation`,
  une passe manuelle déterministe, accord inter-passes et accord humain « non mesurés ». Voir
  la section 6.3 et [`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl).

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

## 6. Analyse pré-enregistrée de `final` et `ablation`

État au 9 décembre 2026 : le tag `gel-agent` est **confirmé sur `origin`** (`ce6fcc4a8875…`). Les
étiquettes T sont figées et hashées (section 6.3). Les résultats du final (**80/80** terminées) sont
établis et rapportés dans `sections_resultats.md` ; le tableau 6.1 en est le recopiage prévu lors de
l'assemblage. L'ablation n'a pas été mesurée : **arrêtée le 26/11 avec 0 tâche terminée** (§ 6.2).
Les chiffres intermédiaires de `dev_easy` ne sont pas des résultats publiables et ne sont pas repris
ici.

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

**Explication correcte (juge v2)** : non mesurée à ce stade ; l'évaluation des explications est en
attente.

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

`[À COMPLÉTER après les passes : tableaux par nature, famille, étendue, source, mois, dépôt, taille
du patch, nombre de FAIL_TO_PASS, présence d'un test_patch ; effectifs et taux, sans test pour les
sous-groupes de moins de 10 tâches.]`

---

## 7. Protocole d'évaluation des explications

Objectif : comparer en aveugle la fiche RootCause de A1 avec celle de la version de référence
(même modèle, **un seul appel**, entrée = issue + top 5 des fonctions fourni par la localisation,
**sans preuves d'exécution**). Les explications de référence seront produites plus tard par
l'autre agent dans `eval/results/baseline_explain/` ; aucun chiffre de qualité n'est publié ici.

### 7.1 Construction des paires

`build_kit.py` joint les rapports A1 (`a1.cause`, `a1.candidats`) et les explications de référence,
récupère l'issue et le patch de référence via `eval.swe_harness.load_task`, tire l'ordre A/B avec la
graine 42 et refuse toute fiche contenant un marqueur de provenance. Il écrit `paires.jsonl`, un
`mapping.json` **séparé** (jamais joint aux fiches ni aux CSV), une page HTML par tâche et un
manifeste avec empreintes. Les deux fiches ont exactement les mêmes champs et la même mise en forme.

### 7.2 Grille et feuille d'annotation

Quatre critères notés de 1 à 5 — cause correcte, emplacement correct, preuves vérifiables et
pertinentes, clarté — plus une préférence globale A / B / égalité. La grille est ancrée sur le patch
de référence, ouvert à l'annotateur seulement : il ne doit voir ni `test_patch`, ni `FAIL_TO_PASS`
/ `PASS_TO_PASS`, ni résultat de run. L'absence de preuves d'exécution n'est pas pénalisée (la
référence en est également privée). La feuille `annoter.html` est autonome, hors ligne, sauvegarde
localement et exporte un CSV par fiche.

### 7.3 Scoring

`score.py` désanonymise via `mapping.json` puis calcule : moyennes par source et par critère avec
IC 95 % bootstrap (graine 42, 2 000 rééchantillonnages), test de Wilcoxon apparié bilatéral sur
`A1 − référence` (exact jusqu'à 20 différences, approximation normale au-delà), kappa de Cohen
pondéré (poids quadratiques) entre annotateurs, préférence globale désanonymisée, et kappa
humain / juge dès que les notes du juge LLM existent. Tant qu'elles n'existent pas, l'accord
humain / juge est **non mesuré**. Les comparaisons par critère ne sont pas corrigées pour la
multiplicité et restent descriptives.

**Limites.**

- « Le top 5 donné à la version de référence est classé en partie avec l'exécution (SBFL) ; la
  comparaison mesure seulement l'apport des preuves d'exécution DANS le prompt d'explication, et
  sous-estime probablement l'apport total du système. »
- Depuis le 25/11/2026, le juge LLM reçoit lui aussi le patch de référence, pour une notation
  après coup (écart au protocole : [`docs/analyse_prevue.md`](../analyse_prevue.md) § 6) ; il ne
  sait pas quel système a produit quelle fiche.

### 7.4 État du test

Test fonctionnel sur `dev_easy` uniquement : 14 rapports avec fiche A1 appariés à des explications
de référence **factices** générées par `selftest.py`, deux annotateurs factices et un juge factice.
La chaîne complète passe (déterminisme graine 42, anonymisation, pages hors ligne, export CSV,
désanonymisation, IC, Wilcoxon, kappas). Ces notes sont synthétiques : aucune mesure de qualité
n'est publiée. Le kit sera lancé sur `final` après les 80 tâches et le dépôt des explications de
référence réelles ; les étiquettes T ne sont ni transmises à l'agent ni injectées dans le kit.

Code et protocole : [`eval/explain_eval/`](../../eval/explain_eval/),
[`grille.md`](../../eval/explain_eval/grille.md),
[`annoter.html`](../../eval/explain_eval/annoter.html),
[`README.md`](../../eval/explain_eval/README.md).

---

## 8. Limites et menaces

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
   implémentée ; le LoRA T3' est entraîné, mais son évaluation reste en attente.
10. **Ce qui n'est pas mesuré** : coût en jetons consolidé, taux de réussite par dépôt (les tableaux
    par dépôt seront descriptifs), qualité des explications au-delà du juge v2, robustesse à des
    issues non anglophones, et généralisation à des dépôts hors Python.
11. **Ablation non mesurée** : l'ablation réduite (30 tâches, A1 complet contre BM25 seul) a été
    arrêtée le 26/11 avec **0 tâche terminée** ; aucun effet de la localisation sur les résolutions
    n'est donc mesuré. La comparaison A1 / BM25 seul sur les **79 tâches valides du final** (Acc@5
    fichier **58 contre 57**, fonction **37 contre 34**) est descriptive et ne remplace pas
    l'ablation. `[P] [R] [F]`

---

## 9. Conclusion et prochaines étapes

### 9.1 Ce qui est établi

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
- Les 140 étiquettes T sont figées et hashées ; l'échantillon stratifié de 60 tâches est tiré mais
  non relu, et les accords inter-passes / humain restent « non mesurés ».

### 9.2 Ce qui n'est pas encore établi

- Le taux de résolution sur de vrais bugs : A1 est à 0/11 sur les tâches valides de `tuning`, mais
  l'ensemble est partiel (12/20) et A0 n'est pas mesuré. Aucune conclusion A0/A1 n'est possible.
- L'effet des corrections F3 sur `dev_easy` : la file d'attente continue n'a pas fini ; les
  chiffres intermédiaires ne sont pas publiables.
- Les résultats sur `final.txt` sont établis et rapportés dans `sections_resultats.md` ; ils restent
  à recopier dans la section 6.1 lors de l'assemblage. L'ablation réduite (30 tâches) n'est **pas
  mesurée** : arrêtée le 26/11 avec **0 tâche terminée**, aucun effet de la localisation sur les
  résolutions n'est établi ; la comparaison A1 / BM25 seul sur les 79 tâches du final (fichier 58
  contre 57, fonction 37 contre 34) est descriptive.
- La fiabilité des étiquettes T : une seule passe manuelle, sans relecture de l'échantillon ; les
  accords inter-passes et humain ne sont pas mesurés.

### 9.3 Prochaines étapes

1. Terminer les passes restantes (évaluation T3', explications) sans lire leurs résultats détaillés
   avant la fin ; l'ablation reste arrêtée (0 tâche, écart documenté en § 4.3 et § 6.2).
2. Recopier les résultats du final dans la section 6.1 et les croisements de la section 6.3 avec les
   taux, IC de Wilson, McNemar et sous-groupes prévus, en croisant avec `eval/labels/labels.jsonl` ;
   marquer toute analyse ajoutée après coup comme exploratoire.
3. Après les 80 tâches, déposer les explications de la version de référence dans
   `eval/results/baseline_explain/`, lancer le kit E sur `final` et remplir la section 7.4 avec les
   notes réelles ; l'accord humain / juge reste « non mesuré » tant que le juge n'a pas été lancé.
4. Décider, sur ces chiffres seulement, de la suite : consolidation du pipeline, recherche dense,
   ou arrêt de l'axe « agent » au profit de la localisation.

### 9.4 État des livrables de cette session

| Livrable | État | Emplacement |
|---|---|---|
| Rapport de projet | rédigé et clos pour R / L / T ; résultats agent en attente | [`docs/rapport/rapport.md`](rapport.md) |
| Mesure de localisation sur 400 paires | terminée : 399 mesurées, 1 exclue ; `ruff` passe | [`eval/loc_pairs.py`](../../eval/loc_pairs.py), [`eval/results/loc_pairs/loc_pairs.json`](../../eval/results/loc_pairs/loc_pairs.json) |
| Étiquettes `final` / `ablation` | terminées : 140 étiquettes, 80 / 60 ; échantillon tiré non relu | [`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl), [`eval/labels/echantillon_humain.md`](../../eval/labels/echantillon_humain.md) |
| Kit d'évaluation des explications (E) | prêt et testé sur `dev_easy` avec données factices ; non lancé sur `final` | [`eval/explain_eval/`](../../eval/explain_eval/), [`grille.md`](../../eval/explain_eval/grille.md) |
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
