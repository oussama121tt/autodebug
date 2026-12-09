# Fine-tuning T3' — section de rapport (brouillon)

> Brouillon pré-enregistré : la méthode et la règle de succès sont écrites **avant** toute mesure
> sur `dev_easy`. Les résultats d'entraînement sont remplis (§ 5.1) depuis `eval/results/t3/` ; les
> résultats d'évaluation restent `[À COMPLÉTER]` jusqu'à la publication des statistiques T3'. Aucun
> résultat de `final.txt` / `ablation.txt` n'est lu ni reporté ici. Ce brouillon n'exécute ni GPU,
> ni Podman, ni llama-server : seul un test à blanc sur deux dépôts jouets a été fait (voir § 6).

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

`[À COMPLÉTER : nombre de tâches réellement évaluées par modèle, 39 au maximum]`

| Modèle | Tâches | Réussites | Taux | IC 95 % (Wilson) |
|---|---:|---:|---:|---|
| 2B base | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |
| 2B + LoRA | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |
| 9B (référence) | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |

`[À COMPLÉTER : McNemar — paires appariées, base réussi / LoRA échoué, base échoué / LoRA réussi, p exact bilatéral]`

`[À COMPLÉTER : décision selon la règle de succès de la section 7]`

**Export et environnement GPU** : l'export GGUF Q4_K_M a réussi sur le meilleur adaptateur
(pas 87) — **1 285 207 680 octets**, SHA-256 tronqué `b22f43a19699b8dc` ; le 2B de base a suivi
la même chaîne sans adaptateur (`18775d8c64b57371`). llama-server a chargé les deux modèles le
26/11 à 06:24 avec les options de l'évaluation. Aucune mesure de qualité GPU supplémentaire.
Source : `eval/results/t3/export.json`.
