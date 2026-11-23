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
5. Le jeu complet (`eval/inventory_full.py`) n'est pas branché dans `eval/inventory.py` : si le
   chef de projet veut que l'inventaire principal utilise le split `test`, c'est une décision à
   prendre (cela changerait les effectifs du pool, donc potentiellement les ensembles figés).
