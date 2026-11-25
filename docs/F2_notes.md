# F2 — notes de données (branche `f-donnees`, 23 novembre 2026)

Périmètre : inventaire complet de SWE-rebench, `eval/sets/dev_easy.txt`, et demandes à l'agent
qui travaille sur le code. Aucune image Docker n'a été téléchargée ni lancée.

## 1. Pourquoi `eval/inventory.py` ne charge que 6 542 tâches SWE-rebench

**Ce n'est pas un problème de révision.** La révision épinglée dans `eval/inventory.py`
(`89cdfbab4ab1bd8f5a658bb212d1b63624f4f881`) est bien celle du jeu complet. Le dépôt Hugging
Face `nebius/SWE-rebench` publie **deux splits** à cette révision :

| Split | Fichiers | Lignes | Rôle (carte du jeu) |
|---|---|---|---|
| `test` | `data/test-00000-of-00002.parquet`, `data/test-00001-of-00002.parquet` | **21 336** | jeu complet (« over 21,000 issue–pull request pairs ») |
| `filtered` | `data/filtered-00000-of-00001.parquet` | **6 542** | sous-ensemble curé, base du classement SWE-rebench |

`eval/inventory.py` déclare :

```python
REBENCH_FILES = ["data/filtered-00000-of-00001.parquet"]
```

Il lit donc **uniquement le split `filtered`**, d'où exactement 6 542 lignes brutes
(`inventory_report.json`, `lignes_brutes.rebench = 6542`). Les deux fichiers du split `test`
ne sont jamais ouverts. La carte du jeu confirme les effectifs (`num_examples: 21336` pour
`test`, `6542` pour `filtered`) ; aucune autre révision n'est nécessaire.

**Nuance importante.** Le split `test` contient 14 748 lignes **sans `docker_image`** ; avec les
mêmes filtres que `eval/inventory.py`, il ne reste que **6 518 tâches éligibles** (voir § 2).
Le split `filtered` est donc presque équivalent au jeu complet *après filtrage*, mais il ne
permet pas de savoir quelles tâches ont été écartées ni pourquoi. `eval/inventory.py` n'est
**pas modifié** (consigne) : le constat et le jeu complet vivent dans `eval/inventory_full.py`.

## 2. Inventaire complet — `eval/inventory_full.py`

Commande : `python -m uv run python -m eval.inventory_full` (option `--write-dev-easy` pour
régénérer `eval/sets/dev_easy.txt`). Le script télécharge les deux parquets `test` (révision
épinglée, cache `data/raw/`), puis écrit **des métadonnées seulement** dans
`data/inventory_full/` (non versionné) :

- `rebench_full_metadata.parquet` — une ligne par tâche retenue : `instance_id`, `repo`,
  `pr_url`, `created_at`, `docker_image`, `n_fail_to_pass`, `patch_files`, `patch_py_files`,
  `patch_hunks`, `patch_added_lines`, `patch_removed_lines`, `single_py_file`, `single_hunk`,
  `dev_easy_eligible`. Ni patch, ni énoncé, ni test.
- `rebench_full_report.json` — effectifs, rejets, répartitions, SHA-256 des sorties.

Filtres identiques à `eval/inventory.py` (URL de PR connue, patch touchant un `.py`,
`FAIL_TO_PASS` non vide, `docker_image` renseignée, dédoublonnage par URL de PR).

Résultat mesuré (23/11/2026) :

| Étape | Effectif |
|---|---|
| Lignes brutes du split `test` | 21 336 |
| Rejetées : patch non Python | 70 |
| Rejetées : `docker_image` absente | 14 748 |
| Rejetées : `FAIL_TO_PASS` vide / sans URL ou date | 0 |
| Éligibles avant dédoublonnage | 6 518 |
| Doublons d'URL de PR retirés | 0 |
| **Pool final** | **6 518** (1 786 dépôts) |
| Patch = 1 seul fichier `.py` | 2 607 |
| Patch = 1 seul hunk | 1 293 |
| Éligibles « faciles » (1 fichier `.py` + 1 hunk) | 1 292 |

SHA-256 de `rebench_full_metadata.parquet` :
`c47fbfe73cfad97a826da78fa4b676e81678db9bbeaf6ddc0ef71e2399109071`.

## 3. `eval/sets/dev_easy.txt`

### Méthode (déterministe)

1. Partir du pool complet ci-dessus (SWE-rebench split `test`, 6 518 tâches).
2. Garder les tâches éligibles « faciles » : **un seul fichier modifié, Python, un seul hunk**,
   au moins un `FAIL_TO_PASS`, `docker_image` déclarée (1 292 tâches).
3. Retirer toute tâche présente dans les six ensembles figés, **par `instance_id` et par URL de
   PR** (29 tâches éligibles retirées ; 1 263 restantes). Les ensembles figés n'ont pas été
   modifiés ; leurs six SHA-256 sont conformes après l'opération.
4. Trier les candidates par `instance_id`, mélanger avec `random.Random(42)`, puis prendre dans
   l'ordre en s'arrêtant à **40** tâches et en refusant un dépôt déjà représenté **3 fois**.
5. Écrire une tâche par ligne, UTF-8, fins de ligne LF, puis trier le fichier final par
   `instance_id` (la sélection, elle, suit la graine 42).

Aucune image Docker n'est vérifiée sur un registre : « image déclarée » signifie seulement que
le champ `docker_image` est non vide. L'existence des images n'est **pas mesurée**.

### Contrôles passés

| Contrôle | Résultat |
|---|---|
| Taille | 40 tâches |
| Lignes LF, une par tâche | oui |
| Patch 1 fichier `.py` + 1 hunk (les 40) | oui |
| `FAIL_TO_PASS` ≥ 1 (les 40) | oui |
| `docker_image` non vide (les 40) | oui |
| URL de PR distinctes | oui |
| Intersection avec les 6 ensembles figés (`instance_id`) | vide |
| Intersection avec les 6 ensembles figés (URL de PR) | vide |
| Dépôts distincts | 36 |
| Maximum par dépôt | 3 (`tobymao/sqlglot`) |

**SHA-256 de `eval/sets/dev_easy.txt` :**
`034b01463c1a002afc791969dec91b76c49a9ade382b2721abe32cde69b0c293`

### Répartition par dépôt (36 dépôts)

| Dépôt | Tâches |
|---|---|
| tobymao/sqlglot | 3 |
| astanin/python-tabulate | 2 |
| ucfopen/canvasapi | 2 |
| Delgan/loguru | 1 |
| Lucas-C/pre-commit-hooks | 1 |
| NREL/hescore-hpxml | 1 |
| PMEAL/porespy | 1 |
| alanmcruickshank/sqlfluff | 1 |
| canonical/charmcraft | 1 |
| childsish/dynamic-yaml | 1 |
| cloud-custodian/cloud-custodian | 1 |
| dhatim/python-license-check | 1 |
| dropbox/stone | 1 |
| fsspec/filesystem_spec | 1 |
| googleapis/python-storage | 1 |
| hgrecco/pint | 1 |
| hhm970/c10-games-tracker-project | 1 |
| iris-hep/func_adl | 1 |
| jdb78/pytorch-forecasting | 1 |
| juju/python-libjuju | 1 |
| lark-parser/lark | 1 |
| lincc-frameworks/nested-pandas | 1 |
| macbre/sql-metadata | 1 |
| nipreps/nibabies | 1 |
| numba/numba | 1 |
| optuna/optuna | 1 |
| ownaginatious/mixpanel-jql | 1 |
| palantir/python-jsonrpc-server | 1 |
| pydicom/pydicom | 1 |
| pyvista/pyvista | 1 |
| reframe-hpc/reframe | 1 |
| simonsobs/ocs | 1 |
| spdx/tools-python | 1 |
| tophat/syrupy | 1 |
| ttu/ruuvitag-sensor | 1 |
| zalando-stups/senza | 1 |

### Répartition par mois de création (`created_at`)

| Mois | Tâches |
|---|---|
| 2016-10 | 1 |
| 2018-04 | 1 |
| 2018-06 | 1 |
| 2018-10 | 1 |
| 2019-02 | 1 |
| 2019-03 | 1 |
| 2019-12 | 1 |
| 2020-03 | 1 |
| 2020-04 | 3 |
| 2020-05 | 1 |
| 2020-08 | 1 |
| 2020-09 | 1 |
| 2020-11 | 1 |
| 2021-02 | 1 |
| 2021-05 | 1 |
| 2021-07 | 1 |
| 2021-08 | 1 |
| 2021-10 | 1 |
| 2022-05 | 1 |
| 2022-08 | 1 |
| 2023-02 | 1 |
| 2023-03 | 2 |
| 2023-04 | 1 |
| 2023-05 | 1 |
| 2023-06 | 1 |
| 2023-10 | 1 |
| 2024-01 | 1 |
| 2024-03 | 1 |
| 2024-04 | 2 |
| 2024-05 | 1 |
| 2024-06 | 2 |
| 2024-10 | 1 |
| 2024-12 | 1 |
| 2025-01 | 1 |
| 2025-02 | 1 |

### Choix et limites

- `dev_easy.txt` est tiré **uniquement de SWE-rebench** (split complet), pas de SWE-bench-Live
  ni du leaderboard : cela garde un seul format de tâche et une source unique pour un ensemble
  de développement. Aucune tâche des six ensembles figés n'y figure.
- `NREL/hescore-hpxml` figure parmi les 40 : le README du projet note que ce dépôt est
  introuvable sur GitHub (« Repository not found »). L'image Docker peut néanmoins exister ;
  ce point n'est **pas mesuré**. À remplacer si un jour l'ensemble sert à une mesure publiée.
- Le split `test` contient 14 748 tâches sans image : leur absence d'image n'est pas une erreur
  de lecture, c'est le filtre `docker_image` d'`eval/inventory.py`.

## 4. Demandes pour l'autre agent (code / outillage)

1. **Bugs jouets : `pipeline.run_case` ne lit que `issue.txt`.** Les 24 nouveaux jouets suivent
   le contrat demandé (`issue.md`). Il faut soit accepter `issue.md` quand `issue.txt` est
   absent, soit passer explicitement `issue_file=case / "issue.md"` (le paramètre existe déjà).
   `eval/toybugs_eval.py` suppose aussi 3 cas et `oracle/reference.patch` : il doit parcourir
   les 27 dossiers, lire `meta.json`, `issue.md` ou `issue.txt`, `oracle/patch.diff` ou
   `oracle/reference.patch`, et exécuter `oracle/test_hidden.py` (copié dans `repo/tests/` d'une
   copie temporaire) pour le critère « corrige vraiment ».
2. **Vérificateur fourni :** `python -m scripts.verify_toybugs` (27/27 au 23/11/2026). À
   brancher dans la CI ou à lancer avant toute mesure K5.
3. **Aucune dépendance nouvelle** n'a été ajoutée ; `pyproject.toml`, `uv.lock` et
   `eval/inventory.py` sont intacts.
4. `eval/sets/dev_easy.txt` est un **nouveau** fichier ; les six ensembles figés sont
   inchangés (hash vérifiés en fin de travail).
5. **Décision confirmée par le chef de projet : le split `test` n'est pas branché dans
   `eval/inventory.py`.** L'inventaire principal garde le split `filtered` (6 542 tâches) ;
   `eval/inventory_full.py` reste un outil séparé et les ensembles figés ne changent pas.

## 5. D4 — paires issue → correction (`eval/sets/mined_pairs.jsonl`)

Branche `f-paires`, créée depuis `f-donnees`. Aucune image Docker, aucun clone : uniquement des
appels à l'API GitHub (métadonnées, texte des issues, listes de fichiers). Le jeton est lu dans
`GITHUB_TOKEN` ; repli documenté sur `gh auth token` (le script ne fait que des `GET`/requêtes
GraphQL de lecture). Respect des quotas : 28 recherches/min (limite 30), attente sur
`X-RateLimit-Reset`, reprise exponentielle sur 403/429 et 5xx, journal d'état dans
`data/pairs/` (ignoré par Git) permettant la reprise après coupure.

### 5.1 Méthode

- Recherche : `is:pr is:merged language:Python linked:issue created:<curseur>`, triée par date de
  création décroissante, curseur avancé d'une page à l'autre (aucune pagination au-delà de la
  limite des 1 000 résultats). Les PR fusionnées sont vérifiées via GraphQL (`merged`,
  `baseRefOid`, `closingIssuesReferences`), ce qui donne l'issue fermée par la PR et le commit de
  base.
- **Dépôts exclus** (3 553 uniques) : six ensembles figés, `dev_easy.txt`, 6 518 tâches
  éligibles de l'inventaire complet et 21 336 lignes du split `test` brut (17 + 20 + 45 + 60 +
  158 + 0 + 36 + 1 581 + 1 679 contributions avant dédupes).
- Garde-fous par paire : PR fusionnée ; issue **créée après le 2026-03-02** (`createdAt ≥
  2026-03-03T00:00:00Z`), `CLOSED`/`COMPLETED`, **≥ 30 mots** (titre + corps) ; au moins un
  fichier `.py` modifié **hors tests** (`tests/`, `test/`, `test_*.py`, `*_test.py`,
  `conftest.py` exclus) ; au plus **5 paires par dépôt**.
- « Problème, pas fonctionnalité évidente » (heuristique déterministe, dans le script) : rejet
  si une étiquette contient *feature/enhancement/rfc/proposal/suggestion*, si le titre commence
  par `feat`/`feature`/`Add`/`Allow`/`Support`/`Implement`/etc., si le titre est un ticket de
  planification (`F7b-12`, `T12`, `refactor:`, `Can … ?`, etc.), ou si ni le titre ni le corps ne
  contiennent de marqueur de défaillance observée (erreur, exception, crash, échec, faux,
  inattendu, régression, « does not work », « cannot », fuite, ralentissement, etc.).
- Le JSONL contient : dépôt, numéros/URL de l'issue et de la PR, titre et texte de l'issue,
  étiquettes, dates, `base_commit`, liste des fichiers `.py` hors tests avec
  ajouts/suppressions, total de lignes modifiées. **Aucun patch, diff ou code de correction.**
- Commandes : `python -m uv run python -m eval.mine_pairs` (400 paires),
  `python -m uv run python -m eval.mine_pairs --check` (validation hors ligne).

### 5.2 Effectifs et répartition

| Mesure | Valeur |
|---|---|
| PR examinées | 1 401 |
| Paires retenues | **400** (28,6 % des PR examinées) |
| Dépôts distincts | **289** |
| Maximum par dépôt | **5** (8 dépôts au plafond) |
| Histogramme paires/dépôt | 1 : 221 ; 2 : 44 ; 3 : 13 ; 4 : 3 ; 5 : 8 |
| Issues créées en 2026-03 / 08 / 09 / 10 / 11 | 1 / 1 / 2 / 4 / **392** |
| PR fusionnées en 2026-11 | 400 |
| Mots par issue (min / médiane / max) | 35 / 245 / 3 147 |
| Fichiers `.py` par paire | 1 : 147 ; 2–5 : 178 ; ≥ 6 : 75 (max 48) |
| Lignes modifiées cumulées (fichiers `.py` hors tests) | 93 688 |

Dépôts au plafond de 5 : `Ajmalpshaik/Heron-AutoCAD`, `BEGINWITHF/real-time-manim`,
`PrefectHQ/fastmcp`, `RobTand/prismaquant`, `adambarber/crawlutron`, `kirodotdev/KiroCrew`,
`vergil-project/vergil-tooling`, `wkambale/pymomo`.

### 5.3 Rejets par motif (un motif principal par PR examinée, total 1 001)

| Motif | Nombre |
|---|---:|
| `pas_de_symptome_de_probleme` | 300 |
| `demande_de_fonctionnalite` | 282 |
| `sans_py_hors_tests` | 165 |
| `tache_ou_spec` | 164 |
| `issue_trop_courte` | 48 |
| `issue_trop_ancienne` | 14 |
| `issue_non_fermee` | 13 |
| `sans_issue_liee` | 6 |
| `plafond_depot` | 6 |
| `issue_deja_utilisee` | 2 |
| `trop_de_fichiers` | 1 |

### 5.4 Gel du fichier et limites

**SHA-256 de `eval/sets/mined_pairs.jsonl` (figé avant toute mesure) :**
`acfaa08f187fbb5f5280394421c42fea09a5726b68a4b2e6088d4d24145f23b9`

Contrôles de `--check` : 400 lignes JSONL LF, taille dans [300, 500], ≤ 5/dépôt, aucune
issue avant le seuil, ≥ 30 mots, au moins un `.py` hors tests, aucun champ de code, aucun dépôt
des ensembles exclus, aucune issue dupliquée, **SHA-256 conforme**.

Limites connues : l'exploration part des PR fusionnées les plus récentes, donc 392 issues sur
400 datent de novembre 2026 (biais temporel) ; « image/env reproductible » n'est **pas mesuré** ;
l'appartenance d'un dépôt à la langue Python vient du qualificatif de recherche GitHub et n'est
pas re-vérifiée par un appel supplémentaire. Les textes d'issues peuvent contenir des extraits de
code de reproduction (ce n'est pas du code de correction).

## 6. Étiquetage T — gel du 25 novembre 2026

Le tag `gel-agent` étant confirmé sur `origin` (`ce6fcc4a887520bfefffcaf0756e46ca525fd615`), les
140 tâches de `final.txt` (80) et `ablation.txt` (60) ont été étiquetées le 25 novembre 2026.
Méthode : une passe manuelle déterministe, à partir de `problem_statement`, du patch de référence
et de la liste des chemins modifiés ; ni `test_patch`, ni `FAIL_TO_PASS`, ni `PASS_TO_PASS`, ni
résultat de run n'ont été utilisés. Le LLM local en deux passes prévu par
[`docs/analyse_prevue.md`](analyse_prevue.md) n'a pas été lancé (mission sans `llama-server`,
sous-agents indisponibles) : l'accord inter-passes et l'accord humain sont **non mesurés**. Les
étiquettes n'ont pas été transmises à l'agent évalué.

**SHA-256 figés avant l'ouverture des résultats :**

| Fichier | SHA-256 |
|---|---|
| `eval/labels/labels.jsonl` | `f9731097c8b78f4b6e70465a74229a60bc936a34ecf25f7ca153695104f06486` |
| `eval/labels/echantillon_humain.md` | `5a9efad897b6e493abcd75d01b6e5f9ba4c66635132c7b4d7a7d975b898ac2b9` |
| `data/analysis/labels_final.json` (local) | `07248242b4cad34f3717b50543195db30fb150288518e7b7ea877714a00553c0` |
| `data/analysis/labels_ablation.json` (local) | `118314cac74d9f27210fa1a3fb162cbcc84154a3966a3111d6b6df0c994862a2` |

Contrôles : 140 lignes uniques, 80 `final` + 60 `ablation`, intersection vide ; natures bug 109 /
fonctionnalité 31 ; `non classable` 0. Échantillon stratifié graine 42 : 30 par ensemble, tiré mais
non relu. Les fichiers `data/analysis/*.json` restent locaux (répertoire `data/` ignoré) ; seuls
les deux livrables sous `eval/labels/` sont versionnés.

## 7. T3' — FT1, sources et licences (branche `f-ftdata`, 25 novembre 2026)

Objectif : apprendre à Qwen3.5-2B à écrire **un seul** test pytest de reproduction, au format JSON
exact du nœud `reproduce` de l'agent gelé (`prompts/reproduce.md`, lu sans modification). Aucun GPU,
aucun `llama-server`, aucun Podman, aucune lecture des patchs ou des résultats de `final`.

### 7.1 Licences vérifiées

| Ressource | Licence | Preuve |
|---|---|---|
| `SWE-bench/SWE-smith-py` (Hugging Face) | **MIT** | `cardData.license = "mit"` et tag `license:mit`, API HF `.../api/datasets/SWE-bench/SWE-smith-py` |
| `nebius/SWE-rebench` (Hugging Face) | **CC BY 4.0** | `cardData.license = "cc-by-4.0"` et tag `license:cc-by-4.0`, API HF `.../api/datasets/nebius/SWE-rebench` |
| `Qwen/Qwen3.5-2B` (tokenizer uniquement) | **Apache 2.0** | tag HF `license:apache-2.0`, API HF `.../api/models/Qwen/Qwen3.5-2B` |

Attribution à conserver dans toute diffusion des données dérivées : SWE-smith (MIT), SWE-rebench
(CC BY 4.0, Nebius), Qwen3.5-2B (Apache 2.0). Les dépôts miroirs `swesmith/*` portent en plus leur
propre licence amont (ex. `oauthlib/oauthlib` en BSD-3-Clause) : la licence du miroir n'a **pas**
été relevée pour les 117 dépôts retenus (non mesuré).

### 7.2 Exclusion par dépôt

Règle appliquée avant toute extraction : est exclu **tout dépôt** apparaissant dans `final.txt`,
`ablation.txt`, `compare.txt`, `tuning.txt`, `dev_easy.txt`, `loc200.txt` ou `mined_pairs.jsonl`,
même si seule une autre tâche de ce dépôt y figure. Le nom de tâche `owner__repo-123` est converti
en `owner/repo` ; pour SWE-smith, le miroir `swesmith/owner__repo.<sha>` est ramené à son dépôt
amont `owner/repo`. Seules les listes d'identifiants ont été lues, jamais les patchs/résultats.

| Source | Méthode | Effectif mesuré |
|---|---|---|
| Ensembles figés | lignes lues (80 + 60 + 20 + 20 + 40 + 200 + 400) | **582 dépôts uniques exclus** |
| SWE-smith-py | 11 shards `data/train-*.parquet` (révision épinglée HF) | 50 908 lignes, 131 miroirs ; 10 830 lignes exclues par dépôt amont, **117 miroirs restants**, 40 078 avec `FAIL_TO_PASS`, 30 815 avec une issue ≥ 20 mots |
| SWE-rebench | split `test` complet déjà dans `data/raw/`, métadonnées `data/inventory_full/` | 6 518 tâches éligibles, toutes créées **avant le 2026-03-02** ; 2 403 exclues par dépôt, **4 115 retenues** dans 1 581 dépôts |

Le tokenizer Qwen3.5-2B a été téléchargé (4 fichiers, `data/raw/Qwen__Qwen3.5-2B-tokenizer/`, ignoré
par Git) et le paquet CPU `tokenizers` installé dans l'environnement local uniquement :
`pyproject.toml` et `uv.lock` restent inchangés. Le comptage de tokens est fait sur CPU avec ce
tokenizer, pas estimé. Script reproductible : `python -m training.audit_t3_sources --all-smith`,
sortie `data/ft/source_audit.json` (données locales, non versionnées).

## 8. T3' — FT2 / FT3, méthode

### 8.1 Construction des exemples (FT2)

`python -m training.build_t3_data --target-smith 2000 --target-rebench 1000` :

- **SWE-smith-py** : pour chaque miroir `swesmith/*` admissible, clone léger de la branche par défaut
  (ces miroirs sont des instantanés sans historique : le hash court du nom désigne le commit amont,
  pas un commit du miroir), extraction de la fonction de test visée par
  `FAIL_TO_PASS` dans le dépôt miroir via l'AST Python, en conservant les imports complets du
  fichier et en réémettant les méthodes de test dans une classe `TestRepro`. Les clones sont
  supprimés après extraction de chaque dépôt.
- **SWE-rebench** : même clone au `base_commit` de la tâche ; le test cible est extrait du
  `test_patch` appliqué en mémoire au fichier du dépôt, pour les fonctions dont le nom figure dans
  `FAIL_TO_PASS`. Aucune exécution de test n'est faite.
- **Entrée** : le template exact de `prompts/reproduce.md` avec `feedback = (aucun)`, l'issue, le
  contexte produit par `autodebug.context.reproduction_context` à partir des **3** premiers symboles
  de `RepoIndex(..., exclude_tests=True)` (BM25 v4, importé en lecture seule), les chemins d'import
  réels et 1 à 2 tests existants du module. Les fichiers de tests figurant dans `FAIL_TO_PASS`
  sont exclus de cette liste ; le nom et le corps normalisés du test cible sont vérifiés absents
  de l'entrée, sinon l'exemple est retiré. Le top BM25 et les tests existants sont toujours pris
  sur la version **avec le bug** : branche par défaut du miroir pour SWE-smith, `base_commit` de
  l'instance pour SWE-rebench (un clone distinct par commit).
- **Sortie** : `{"file":"tests/test_repro_<nom>.py","code":"…"}`, sans commentaire ajouté. Un test
  est rejeté s'il utilise une API privée (même contrôle que l'agent), si sa syntaxe est invalide,
  ou s'il fait moins de 5 ou plus de 60 lignes (contrôle fait dans `extract_test`). Le prompt est
  compté avec le tokenizer Qwen3.5-2B sur CPU et rejeté à partir de 6 000 tokens ; l'issue doit
  faire au moins 20 mots ; les doublons sont retirés
  par empreinte du couple (prompt, sortie). Plafond de 40 exemples par dépôt pour chaque source et
  de 3 occurrences par fonction de test cible sur l'ensemble du jeu.
- **Découpage** : tri des dépôts uniques, mélange avec la graine 42, 10 % des dépôts en validation,
  90 % en entraînement ; aucun dépôt n'apparaît dans les deux fichiers. Les dépôts partageant une
  même cible forment une composante indissociable, pour qu'aucune cible du train n'apparaisse en
  validation.
- **Contrôles** : `python -m training.check_t3_data` (six points demandés, rapport
  `data/ft/t3_checks.json`). Les tests cibles ne sont pas réexécutés : « non vérifié par
  exécution ».

### 8.2 Entraînement (FT3)

`training/train_lora_2b.py` charge Qwen3.5-2B en bf16 avec Unsloth (repli `transformers` + PEFT ;
voie TRL optionnelle `--trainer trl`), applique LoRA `r=16`, `alpha=32`, `dropout=0.05`, et masque
tous les tokens du prompt par `-100` : la perte ne porte que sur la sortie JSON. Valeurs par défaut :
`lr=2e-4`, 2 époques, contexte 6 144, batch effectif 16 (`per_device_batch=1`, `grad_accum=16`),
gradient checkpointing. Une évaluation sur la validation est faite à chaque demi-époque ; le meilleur
adaptateur est sauvegardé dans `adapter_best`. L'export GGUF `Q4_K_M` se fait en deux phases :
`convert_hf_to_gguf.py --outtype f16` sur le modèle fusionné, puis `llama-quantize ... Q4_K_M`
(binaire compilé de llama.cpp). Il nécessite la machine GPU et n'est **pas mesuré** ici.

Test à blanc CPU (peu de pas, modèle jouet, sans GPU/Podman/llama-server) :

```
python -m training.train_lora_2b --dry-run --backend peft --max-steps 2 \
  --model hf-internal-testing/tiny-random-LlamaForCausalLM \
  --train-file data/ft/dryrun_model/t3_train.jsonl \
  --val-file data/ft/dryrun_model/t3_val.jsonl \
  --out-dir training/out_dryrun --per-device-batch 1 --grad-accum 1 --max-length 256
```

Commande GPU exacte (à lancer sur la machine GPU, pas ici) :

```
python -m training.train_lora_2b --model Qwen/Qwen3.5-2B \
  --train-file data/ft/t3_train.jsonl --val-file data/ft/t3_val.jsonl \
  --out-dir training/out_t3 --epochs 2 --lr 2e-4 --lora-r 16 --lora-alpha 32 \
  --lora-dropout 0.05 --max-length 6144 --per-device-batch 1 --grad-accum 16 \
  --llama-cpp-dir /chemin/llama.cpp
```

### 8.3 Résultats FT2 / FT3

FT2 — génération complète terminée avec
`python -m training.build_t3_data` : **3 000 exemples**, répartis en 2 796 entraînement et
204 validation. Par source : SWE-smith 1 886 + 114, SWE-rebench 910 + 90. Les 193 dépôts amont
sont répartis en 174 dépôts d'entraînement et 19 de validation, sans chevauchement ; 2 092
fonctions de test cibles distinctes, chaque cible apparaissant au plus 3 fois.

Tokens mesurés avec le tokenizer Qwen3.5-2B sur CPU : prompt entraînement moyenne 1 855,43,
médiane 1 801,5, p95 2 599,25, min 762, max 5 843 ; prompt validation moyenne 1 841,28,
médiane 1 798,5, p95 2 512,05, min 729, max 4 186 (aucun prompt n'atteint 6 000). Sortie
entraînement moyenne 239,34, médiane 200, p95 529,25, min 43, max 1 183 ; sortie validation
moyenne 282,21, médiane 239, p95 605,1, min 67, max 874.

SHA-256 : `t3_train.jsonl` =
`b10054ce892920f0db2d06faa3b2b6f266a1d88c5b162336a9f8c5e0e4e8587d` ;
`t3_val.jsonl` =
`c6d6bbbe44c7a63039f81a30790b9d4f3f963a98560002fca18535692427ff22`.
Statistiques complètes dans `data/ft/t3_stats.json` (données locales, non versionnées).

Contrôles demandés (`python -m training.check_t3_data`, rapport local
`data/ft/t3_checks.json`, résultat global **OK**) :

- fuite du test cible : **0 / 3 000** exemples concernés, nom et corps normalisés absents de
  l'entrée ; les tests existants sont choisis hors `FAIL_TO_PASS` ;
- version avec le bug : **10 / 10** exemples vérifiés (5 SWE-smith miroir figé, 5 SWE-rebench au
  `base_commit`), commits conformes et tests existants hors `FAIL_TO_PASS` dans 10 / 10 cas ;
- cibles répétées : occurrence maximale **3**, **0** cible au-delà de 3 et **0** cible commune
  entre train et validation ;
- exclusions : **0** intersection sur 252 dépôts/miroirs du jeu, avec `final` (80 identifiants),
  `ablation` (60), `compare` (20), `tuning` (20), `dev_easy` (40), `loc200` (200), `synth60`
  (15) et `mined_pairs` (400) ;
- format : **5 / 5** entrées identiques octet pour octet à celles de
  `autodebug.llm.load_prompt("reproduce", ...)` importé en lecture seule ;
- les tests cibles ne sont pas réexécutés : **non vérifié par exécution** (on ne vérifie pas
  qu'ils échouent sur le code bogué).

Les principaux motifs de rejet sont l'en-tête trop long (35 455), l'absence du test dans le
fichier (52 133), les imports privés (8 983 + 3 146 + 189), les attributs privés (2 114), les
tests inextractibles (2 265), les cibles trop répétées (1 812), les dépôts pleins (1 414) et les
fuites cible (68 noms cibles + 193 autres noms `FAIL_TO_PASS`).

FT3 — test à blanc CPU réussi (2 pas, `hf-internal-testing/tiny-random-LlamaForCausalLM`,
`torch 2.5.1+cpu`, `transformers 4.51.3`, `peft 0.15.2`, backend PEFT, contexte réduit à 256
tokens au lieu de 6 144 pour l'essai) : perte de validation 10,374825 puis 10,374668,
adaptateur `training/out_dryrun/adapter_best` sauvegardé, rapport `train_report.json`. Le
meilleur adaptateur est bien sélectionné ; l'export GGUF Q4_K_M est documenté en deux phases
(`convert_hf_to_gguf.py --outtype f16` puis `llama-quantize ... Q4_K_M`) et reste « non mesuré »
sur CPU. Les dépendances CPU ont été installées dans `.venv` uniquement, sans modifier
`pyproject.toml` ni `uv.lock`.
