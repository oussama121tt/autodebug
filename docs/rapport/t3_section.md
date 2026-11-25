# Fine-tuning T3' — section de rapport (brouillon)

> Brouillon pré-enregistré : la méthode et la règle de succès sont écrites **avant** toute mesure
> sur `dev_easy`. Les emplacements de résultats restent `[À COMPLÉTER]`. Aucun résultat de
> `final.txt` / `ablation.txt` n'est lu ni reporté ici. Ce brouillon n'exécute ni GPU, ni Podman,
> ni llama-server : seul un test à blanc sur deux dépôts jouets a été fait (voir § 6).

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
`alpha = 32`, `dropout = 0.05`, `lr = 2e-4`, 2 époques, contexte 6 144 tokens, batch effectif
16 (1 par appareil × 16 accumulation), gradient checkpointing, évaluation tous les demi-époques,
conservation du meilleur adaptateur. Commande GPU exacte et export GGUF en deux phases
(`convert_hf_to_gguf.py --outtype f16` puis `llama-quantize ... Q4_K_M`) sont documentés dans
`docs/F2_notes.md`, section 8.2. L'export GGUF réel et les métriques de qualité sur GPU sont
**non mesurés** sur cette machine.

## 6. Protocole d'évaluation

`eval/t3_eval.py` évalue le composant reproduction **seul** :

- **Jeu** : `eval/sets/dev_easy.txt` (40 identifiants figés) moins la tâche dont l'environnement
  est invalide selon `eval/results/validation_harnais.json`, soit **39 tâches**. Aucun résultat
  de `final` n'est ouvert ; les champs interdits (`patch`, `test_patch`, `FAIL_TO_PASS`,
  `PASS_TO_PASS`) ne franchissent pas `autodebug.task_spec.agent_view`.
- **Fidélité** : prompt, contexte, contrainte d'API publique, critère v2, trois essais, retour
  d'erreur et juge sont ceux de l'agent gelé, importés de `autodebug` en lecture seule
  (`load_prompt`, `RealSteps`, `ReproTest`, `ReproJudge`, `classify_repro_v2` via
  `RealSteps.reproduce`). Le drapeau F3 `repro` est le seul qui modifie le prompt de
  reproduction ; il correspond exactement au prompt utilisé pour construire T3'.
- **Modèles** : `--model 2b`, `2b-lora` ou `9b`, avec `--base-url` du `llama-server` local.
  Les alias HTTP envoyés au serveur sont `qwen3.5-2b`, `qwen3.5-2b-lora` et `qwen3.5-9b` ;
  `--model-name` permet de les remplacer. Pour `2b-lora`, le serveur doit charger l'adaptateur
  avec `--lora` sous l'alias `qwen3.5-2b-lora`. Température 0, 3 essais au plus.
- **Sortie et reprise** : `data/t3_eval/<modele>/resultats.jsonl`, une ligne JSON par tâche
  (verdict, essais, test retenu, prompts, durée). Une tâche déjà présente est sautée sauf
  `--force`.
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

Le LoRA 2B est déclaré **bénéfique** si et seulement si les deux conditions suivantes sont
réunies :

1. `taux(2b-lora) > taux(2b)` sur les tâches évaluées ;
2. test de McNemar exact bilatéral `p < 0,05` sur les paires de tâches évaluées par les deux
   modèles.

Sinon, la conclusion est **« pas d'amélioration démontrée »**, sans interprétation des
intervalles de confiance comme preuve d'équivalence. Les intervalles de Wilson sont rapportés
pour information, et le nombre de tâches sans verdict est indiqué à côté des taux.

## 8. Résultats

`[À COMPLÉTER : nombre de tâches réellement évaluées par modèle, 39 au maximum]`

| Modèle | Tâches | Réussites | Taux | IC 95 % (Wilson) |
|---|---:|---:|---:|---|
| 2B base | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |
| 2B + LoRA | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |
| 9B (référence) | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` | `[À COMPLÉTER]` |

`[À COMPLÉTER : McNemar — paires appariées, base réussi / LoRA échoué, base échoué / LoRA réussi, p exact bilatéral]`

`[À COMPLÉTER : décision selon la règle de succès de la section 7]`

`[À COMPLÉTER : export GGUF Q4_K_M et métriques GPU ; « non mesuré » si l'environnement GPU reste indisponible]`
