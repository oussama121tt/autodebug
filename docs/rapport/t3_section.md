# Fine-tuning T3' — section de rapport (brouillon)

> Brouillon pré-enregistré : la méthode et la règle de succès sont écrites **avant** toute mesure
> sur `dev_easy`. Les résultats d'entraînement (§ 5.1), d'évaluation (§ 8) et l'analyse
> exploratoire de l'échec (§ 8.1) sont remplis depuis `eval/results/t3/`. Aucun résultat de
> `final.txt` / `ablation.txt` n'est lu ni reporté ici. Ce brouillon n'exécute ni GPU, ni Podman, ni
> llama-server : seul un test à blanc sur deux dépôts jouets a été fait (voir § 6).

## 1. Objectif

T3' spécialise **le composant reproduction seul** de l'agent : à partir de l'issue et du dépôt,
le modèle doit écrire **un unique test pytest** au format exact du nœud `reproduce` de l'agent
gelé, `{"file": "tests/test_repro_<nom>.py", "code": "<contenu>"}`. Le reste du pipeline
(localisation, explication, patchs) n'est ni modifié ni réentraîné. L'objectif est de mesurer si
un LoRA 2B approprié améliore ce composant par rapport au même 2B non entraîné, sur les mêmes
tâches et avec le même prompt, le même critère et le même nombre d'essais.

## 2. Sources et licences

| Élément | Licence | Rôle |
|---|---|---|
| SWE-smith-py (`SWE-bench/SWE-smith-py`) | MIT | 2 000 exemples d'entraînement cibles |
| SWE-rebench (`nebius/SWE-rebench`), split `test` | CC BY 4.0 | 1 000 exemples, dont la date de création est antérieure au 2026-03-02 |
| Qwen3.5-2B (`Qwen/Qwen3.5-2B`) | Apache 2.0 | base du fine-tuning et tokenizer |

Les licences ont été vérifiées via l'API Hugging Face et consignées dans `docs/F2_notes.md`,
section 7. Les dépendances CPU (`torch 2.5.1+cpu`, `transformers 4.51.3`, `peft 0.15.2`,
`accelerate 1.6.0`) ont été installées dans `.venv` local ; `pyproject.toml` et `uv.lock` n'ont
pas été modifiés.

## 3. Construction des données (FT2)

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

## 4. Contrôles anti-fuite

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

## 5. Hyperparamètres (FT3)

`training/train_lora_2b.py` : bf16, perte calculée sur la **sortie seulement**, LoRA `r = 16`,
`alpha = 32`, `dropout = 0.05`, `lr = 2e-4`, 2 époques, contexte 4 096 tokens (6 144 prévu : mémoire
GPU dépassée, `docs/analyse_prevue.md` § 6 ; 15 exemples retirés), batch effectif
16 (1 par appareil × 16 accumulation), gradient checkpointing, évaluation tous les demi-époques,
conservation du meilleur adaptateur. Commande GPU exacte et export GGUF en deux phases
(`convert_hf_to_gguf.py --outtype f16` puis `llama-quantize ... Q4_K_M`) sont documentés dans
`docs/F2_notes.md`, section 8.2. L'export GGUF réel et le chargement dans llama-server ont réussi
après l'entraînement (§ 8) ; aucune mesure de qualité sur GPU n'est faite ici.

### 5.1 Déroulement et résultats d'entraînement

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

## 6. Protocole d'évaluation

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

## 7. Règle de succès (écrite avant mesure)

Le critère principal est le **taux de reproduction** (test validé selon le critère v2 et juge
cohérent) sur les 39 tâches appariées. Le 9B sert de référence descriptive et n'entre pas dans
la règle.

Règle du chef de projet, écrite avant la mesure : **T3' est un succès si `taux(2b-lora) >
taux(2b)`**, le test de McNemar exact bilatéral étant rapporté sur les tâches appariées. Une
différence non significative est dite telle, et les intervalles de Wilson ne sont pas lus comme une
preuve d'équivalence. Le nombre de tâches sans verdict est indiqué à côté des taux.

## 8. Résultats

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

**Décision selon la règle de la section 7** : la règle **n'est pas remplie**. Le taux du 2B + LoRA
(5/39 = 12,8 %) n'est pas supérieur à celui du 2B de base (6/39 = 15,4 %) ; le test de McNemar ne
montre aucune différence détectable (3 paires contre 2, p = 1,0000) et les intervalles de Wilson se
recouvrent largement. C'est un **résultat négatif** : l'hypothèse d'un gain du LoRA sur la
reproduction seule n'est pas soutenue par ces 39 tâches. On ne conclut pas non plus à une
équivalence : l'échantillon est petit, le critère est binaire et les IC sont larges.

### 8.1 Analyse de l'échec (exploratoire)

Source : [`eval/results/t3/analyse_echec.md`](../../eval/results/t3/analyse_echec.md), commit
`41389c9`, script `eval/t3_analyse_echec.py` (lecture seule, CPU ; sortie
`data/t3_eval/analyse_echec.json`). Analyse écrite **après** la lecture du résultat ; elle est
**exploratoire** et ne change ni la règle de la section 7 ni le résultat négatif ci-dessus.

| Issue par tâche (39 par modèle) | 2B base | 2B + LoRA | 9B |
|---|---:|---:|---:|
| Réussite (v2 puis juge) | 6 | 5 | 17 |
| Rejet par le juge 9B | 9 | 3 | 7 |
| Réponse mal formée (JSON coupé) | 17 | 13 | 1 |
| Erreur d'import ou de syntaxe | 1 | 3 | 4 |
| API privée | 4 | 4 | 7 |
| Test qui passe sur le code bogué | 0 | 2 | 3 |
| Test qui échoue pour une autre raison | 2 | 9 | 0 |

Principaux constats (détail, exemples et limites dans la source) :

- **Réponses coupées et boucles** : toutes les réponses invalides s'arrêtent à **1 500 tokens**
  (2B : 153/196 appels ; LoRA : 120/183 ; 9B : 6/78) ; la fin répète souvent le même segment.
- **Le LoRA échoue autrement** : sorties valides plus courtes (médiane **117 tokens** contre 289),
  moins de tests qui passent v2 (**8** contre 15) et surtout des fixtures absentes (13 essais),
  `ImportError` (12) et `NameError` (8).
- **Fixtures héritées** : **947/2 796 tests attendus (34 %)** sont des fonctions avec arguments dans
  l'entraînement ; le LoRA reproduit ce motif dans **22/63 sorties valides (35 %)**, contre 1/43
  pour la base et 1/72 pour le 9B. Lien plausible, non démontré.
- **Prompts** : un tiers des appels des 2B dépasse **4 096 tokens** de prompt (2B : 68/196, 35 % ;
  LoRA : 57/183, 31 % ; 9B : 10/78, 13 %), alors que l'entraînement s'est fait sur 4 096 tokens au
  plus.
- **Domaine** : **67 %** de l'entraînement est synthétique (SWE-smith) ; l'évaluation est à **100 %**
  réelle (SWE-rebench). Perte de validation par source : **non mesurée**.
- **Juge** : rejette 9/15 tests v2 de la base, 3/8 du LoRA et 7/24 du 9B.

Limites : analyse a posteriori, catégories définies dans le script, 39 tâches par modèle, aucun
test, classement par dernier essai, causes proposées non démontrées.

### 8.2 Pistes d'amélioration (non testées)

Hypothèses tirées de § 8.1, à évaluer sur un **nouvel** ensemble (pas sur les 39 tâches déjà
lues) ; détail dans le rapport assemblé, § 7.8.2 :

1. arrêter les boucles (pénalité de répétition, arrêt sur segment répété, contrôle de la fermeture
   du JSON) : 17 et 13 tâches mal formées sur 39 pour les deux 2B ;
2. nettoyer les cibles d'entraînement à arguments de fixture (947/2 796, 34 %) ;
3. aligner les longueurs : contextes d'entraînement au-delà de 4 096 tokens, ou prompts coupés à
   la même borne (35 % des appels du 2B la dépassent) ;
4. plus de bugs réels (aujourd'hui 67 % SWE-smith), avec une perte de validation par source ;
5. des exemples avec le retour d'erreur de l'essai précédent, comme à l'évaluation.

Le 9B fait 17/39 sans ajustement : la capacité du modèle reste le facteur principal.

**Export et environnement GPU** : l'export GGUF Q4_K_M a réussi sur le meilleur adaptateur
(pas 87) — **1 285 207 680 octets**, SHA-256 tronqué `b22f43a19699b8dc` ; le 2B de base a suivi
la même chaîne sans adaptateur (`18775d8c64b57371`). llama-server a chargé les deux modèles le
26/11 à 06:24 avec les options de l'évaluation. Aucune mesure de qualité GPU supplémentaire.
Source : `eval/results/t3/export.json`.
