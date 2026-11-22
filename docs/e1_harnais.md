# E1 — Harnais d'évaluation de type SWE-bench

Code : `eval/swe_harness.py` (harnais), `src/autodebug/task_spec.py` (installation, vue de l'agent),
`eval/e1_validate.py` (validation). Résultat : `eval/results/e1_harness.json`.

## Règle

- Conteneur de l'image SWE-rebench de la tâche (`/testbed`, environnement conda `testbed`), `mem_limit` 3 Go.
- Installation selon `install_config` (réseau ouvert pendant cette seule phase, coupé ensuite) :
  `packages` (fichier requirements écrit à partir de la colonne `requirements`, ou liste), puis `pip_packages`,
  puis `install`. `pre_install` (apt) non exécuté. `packages: environment.yml` ignoré : l'environnement conda est
  déjà construit dans l'image.
- Évaluation : dépôt remis à l'état de base, patch de l'agent, `test_patch`, puis `test_cmd` sur les fichiers de
  `test_patch` ; statuts lus dans le résumé `-rA`.
- **Résolu** = tous les FAIL_TO_PASS et tous les PASS_TO_PASS passent. Aucun statut lu = environnement invalide.

## Validation (22 novembre 2026, 01:32)

| Tâche (tuning.txt) | Installation | Référence | Patch vide |
|---|---|---|---|
| construct__construct-1040 | ok | résolue (1/1 F2P, 169/169 P2P) | non résolue |
| datalad__datalad-next-134 | ok | résolue | non résolue |
| reata__sqllineage-550 | ok | résolue (2/2 F2P, 25/25 P2P) | non résolue |

**Référence 3/3, patch vide 0/3 : critère atteint.**

## Tâches à environnement invalide (constat, hors validation)

- **scottwernervt__favicon-17** : la spécification épingle `pytest==7.0.1`, ce qui casse `pytest-asyncio` déjà
  présent dans l'image (`ImportError: cannot import name 'FixtureDef'`) ; la suite ne se charge pas.
- **cta-observatory__lstmcpipe-399** : avec le patch de référence, le P2P `test_rerun_cmd_lstchain_mc_r0_to_dl1`
  télécharge `gamma_test_large.simtel.gz` depuis `cccta-dataserver.in2p3.fr`, nom qui **ne se résout plus, même
  réseau ouvert**. Tâche non résoluble aujourd'hui, indépendamment de l'agent.

Dans E4, chaque tâche commence par ce même contrôle (référence résolue, vide non résolu) ; sinon elle est
classée « environnement invalide » et les agents ne tournent pas.

## Corrections faites pendant la validation

1. `packages: environment.yml` : n'est plus passé à `pip install` (échec « No matching distribution »).
2. `packages: requirements.txt` sans `reqs_path` : le fichier est désormais écrit à partir de la colonne
   `requirements` (avant : « Could not open requirements file »).
Tests : `tests/test_task_spec.py`.
