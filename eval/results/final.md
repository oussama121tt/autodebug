# Évaluation finale — A0 (mini-swe-agent) contre A1 gelé, final.txt, Qwen3.5-9B

> **ÉVALUATION FINALE (final.txt, 80 tâches) : agent gelé (tag gel-agent), configuration F3 = secours,fenetres.**

Installation du harnais : dev_easy a tourné avec l'ancienne procédure (dépendances réinstallées), le final et l'ablation avec la nouvelle (seule « install », comme SWE-bench) : les taux d'environnements valides ne sont pas directement comparables.

## Avancement

- Terminées : **80/80** (environnement valide : 79, dont 73 au sens strict ; invalide : 1).
- Interrompue, à refaire : conan-io__conan-17387.
- À refaire (correctif du harnais) : aucune.
- Non lancées : aucune.

## Résolu

- **Règle stricte** (demandée) : patch + test_patch, tous les FAIL_TO_PASS et tous les PASS_TO_PASS passent ; tâches où la référence passe tout.
- **Règle ajustée** : tous les FAIL_TO_PASS, et les PASS_TO_PASS qui passent avec la référence ici ; tâches où la référence passe tous les FAIL_TO_PASS.

| Mesure | Règle stricte | Règle ajustée |
|---|---|---|
| Tâches | 73 | 79 |
| Résolu A1 | 0/73 = 0 % [Wilson 95 % : 0 ; 5 %] | 0/79 = 0 % [Wilson 95 % : 0 ; 5 %] |
| Résolu A0 (évaluations fiables) | 3/73 = 4 % [Wilson 95 % : 1 ; 11 %] ; non mesuré : 0 | 3/79 = 4 % [Wilson 95 % : 1 ; 11 %] ; non mesuré : 0 |
| McNemar exact A0 seul / A1 seul | 73 paires, 3 / 0, p = 0.25 | 79 paires, 3 / 0, p = 0.25 |

## A1 : reproduction et localisation (tâches à environnement valide)

| Mesure | A1 | BM25 seul |
|---|---|---|
| Reproduction | 22/79 = 28 % [Wilson 95 % : 19 ; 39 %] | — |
| Acc@5 fichier | 58/79 = 73 % [Wilson 95 % : 63 ; 82 %] | 57/79 = 72 % [Wilson 95 % : 61 ; 81 %] |
| Acc@5 fonction | 37/79 = 47 % [Wilson 95 % : 36 ; 58 %] | 34/79 = 43 % [Wilson 95 % : 33 ; 54 %] |

Une tâche non reproduite a des candidats seulement avec la correction « secours » (liste tirée de l'issue, sans exécuter de test).

## Causes d'échec

A1 (première cause) : non reproduit : 42; patch faux : 16; test faux : 15; localisation ratée : 6.

A0 (mode principal, hors évaluation) : patch candidat : 41; pas de correctif : 19; pas de patch : 19. Budget de 20 min épuisé : 0/79. Boucles : non mesuré (trajectoires de mini-swe-agent non sauvegardées).

## Par tâche

| Tâche | Env. | A0 résolu | A1 résolu (ajusté) | Repro A1 | Acc@5 fichier A1 / BM25 | Première cause A1 | Mode A0 |
|---|---|---|---|---|---|---|---|
| youssofal__mtplx-21 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (mtplx/server/openai.py) |
| copier-org__copier-2646 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (copier/_vcs.py) |
| alibaba__opensandbox-426 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (server/src/config.py, server/src/services/docker.py) |
| kubeflow__pipelines-13112 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (sdk/python/kfp/compiler/compiler_utils.py, sdk/python/kfp/dsl/pipeline_task.py) |
| keras-team__keras-22642 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| huggingface__huggingface_hub-4056 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/huggingface_hub/utils/tqdm.py) |
| databricks__dbt-databricks-1428 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (dbt/adapters/databricks/impl.py) |
| containers__ramalama-2487 | strict | oui | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (ramalama/common.py) |
| sqlfluff__sqlfluff-7617 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/sqlfluff/core/templaters/python.py) |
| celestoai__smolvm-172 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| pyinfra-dev__pyinfra-1665 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| alibaba__opensandbox-816 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (server/opensandbox_server/services/validators.py) |
| zarr-developers__virtualizarr-979 | strict | non | non (non) | non | non / non | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (virtualizarr/parsers/kerchunk/translator.py) |
| tox-dev__tox-3904 | ajusté (1 P2P exclus) | non | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| holoviz__param-1117 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| itsdnns__docsight-437 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (app/modules/comparison/routes.py) |
| schemathesis__schemathesis-3933 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| tobymao__sqlglot-7457 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (sqlglot/parsers/bigquery.py) |
| harumiweb__exstruct-113 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| pyinfra-dev__pyinfra-1630 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (src/pyinfra/connectors/ssh.py, src/pyinfra/connectors/sshuserclient/client.py) |
| unit8co__darts-3065 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| pypsa__pypsa-1653 | strict | non | non (non) | non | oui / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (pypsa/statistics/expressions.py) |
| meltano__meltano-9950 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| ultraplot__ultraplot-696 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| psd-tools__psd-tools-593 | strict | non | non (non) | non | non / non | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| pypa__build-1027 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/build/_util.py) |
| agentscope-ai__qwenpaw-3278 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| pennylaneai__pennylane-9298 | strict | non | non (non) | non | non / non | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| raullenchai__rapid-mlx-227 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| beever-ai__beever-atlas-102 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/beever_atlas/agents/ingestion/preprocessor.py, src/beever_atlas/models/api.py) |
| pandas-dev__pandas-64796 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| sqlfluff__sqlfluff-7622 | strict | oui | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/sqlfluff/rules/references/__init__.py) |
| geopython__pygeoapi-2338 | ajusté (3 P2P exclus) | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (pygeoapi/process/manager/postgresql.py) |
| raullenchai__rapid-mlx-228 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| azure-samples__azure-search-openai-demo-3025 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| ucfopen__canvasapi-716 | strict | non | non (non) | oui | oui / non | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| schemathesis__schemathesis-3778 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| pycqa__isort-2491 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (isort/parse.py) |
| astronomy-commons__hats-648 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| apache__iceberg-python-3295 | strict | oui | non (non) | oui | oui / non | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (pyiceberg/expressions/__init__.py) |
| graphistry__pygraphistry-1277 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| pandas-dev__pandas-64816 | strict | non | non (non) | oui | oui / non | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| getmoto__moto-9841 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (moto/apigateway/models.py, moto/kms/models.py) |
| oemof__tespy-921 | strict | non | non (non) | non | oui / non | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| mempalace__mempalace-1004 | ajusté (9 P2P exclus) | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (mempalace/miner.py) |
| dagster-io__dagster-33605 | strict | non | non (non) | non | non / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| agronholm__anyio-1134 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/anyio/to_process.py) |
| tox-dev__tox-3931 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (src/tox/session/cmd/schema.py) |
| koxudaxi__datamodel-code-generator-3071 | strict | non | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | patch candidat (src/datamodel_code_generator/arguments.py) |
| astronomy-commons__lsdb-1349 | ajusté (1 P2P exclus) | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| tox-dev__tox-3846 | strict | non | non (non) | oui | non / oui | localisation ratée (fichier de référence hors top-5) | patch candidat (src/tox/tox_env/python/api.py) |
| pandas-dev__pandas-64797 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (pandas/core/indexes/base.py) |
| delgan__loguru-1451 | strict | non | non (non) | non | non / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (loguru/_error_interceptor.py) |
| getmoto__moto-9903 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (moto/dynamodb/models/__init__.py) |
| koxudaxi__datamodel-code-generator-3046 | strict | non | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| pallets__click-3239 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (src/click/core.py) |
| nesquena__hermes-webui-2056 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (api/config.py) |
| nesquena__hermes-webui-1818 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| agronholm__anyio-1121 | strict | non | non (non) | non | non / non | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (src/anyio/_backends/_asyncio.py) |
| pdm-project__pdm-3759 | ajusté (1 P2P exclus) | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| zauberzeug__nicegui-5914 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| pipecat-ai__pipecat-4283 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/pipecat/turns/user_stop/turn_analyzer_user_turn_stop_strategy.py) |
| schemathesis__schemathesis-4087 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/schemathesis/specs/openapi/adapter/parameters.py) |
| meltano__meltano-9929 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| spack__spack-52244 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| conan-io__conan-19750 | strict | non | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | pas de patch |
| astropy__astropy-19438 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (astropy/io/fits/hdu/hdulist.py) |
| zauberzeug__nicegui-5858 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (nicegui/events.py) |
| tobymao__sqlglot-7187 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| koxudaxi__datamodel-code-generator-3070 | strict | non | non (non) | oui | non / oui | localisation ratée (fichier de référence hors top-5) | patch candidat (src/datamodel_code_generator/parser/base.py) |
| cs-si__eodag-2176 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| pypa__twine-1309 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | patch candidat (twine/__main__.py) |
| genericmappingtools__pygmt-4463 | strict | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| python-wheel-build__fromager-1124 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| tobymao__sqlglot-7479 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (sqlglot/expressions/functions.py, sqlglot/parsers/bigquery.py) |
| hkuds__openharness-217 | strict | non | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/openharness/auth/flows.py) |
| sqlfluff__sqlfluff-7615 | strict | non | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| destine-climate-dt__aqua-2768 | ajusté (1 P2P exclus) | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| vprusso__toqito-1538 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) |
| scikit-learn__scikit-learn-33565 | strict | non | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (sklearn/linear_model/_base.py) |

## Durées (secondes)

Médianes (environnement valide) : A0 360 s (n = 79) ; A1 130 s (n = 79) ; tâche entière 637 s (n = 79). A0 = installation + agent ; A1 = copie hôte + installation + agent ; tâche = pull (si non préchargé) + harnais + A0 + A1 + évaluations. Pull 0 = image déjà présente ou préchargée pendant la tâche précédente.

| Tâche | Pull | Install. harnais | A0 | Appels LLM A0 | A1 | dont reproduce | Tâche |
|---|---|---|---|---|---|---|---|
| youssofal__mtplx-21 | 378.4 | 25.1 | 610.1 | 66 | 70.0 | 26.0 | 1121.9 |
| copier-org__copier-2646 | 64.1 | 23.1 | 490.1 | non mesuré | 835.1 | 788.2 | 1385.7 |
| alibaba__opensandbox-426 | 98.2 | 28.4 | 500.1 | non mesuré | 95.0 | 38.3 | 661.3 |
| kubeflow__pipelines-13112 | 92.7 | 23.1 | 370.1 | non mesuré | 200.0 | 150.5 | 637.9 |
| keras-team__keras-22642 | 1230.1 | 35.7 | 700.1 | non mesuré | 350.1 | 18.9 | 2641.5 |
| huggingface__huggingface_hub-4056 | 108.8 | 14.8 | 355.1 | 46 | 80.0 | 46.5 | 482.7 |
| databricks__dbt-databricks-1428 | 126.9 | 23.1 | 230.0 | 37 | 80.0 | 39.9 | 389.8 |
| containers__ramalama-2487 | 86.9 | 14.8 | 335.1 | non mesuré | 155.0 | 114.0 | 542.4 |
| sqlfluff__sqlfluff-7617 | 99.0 | 23.0 | 515.1 | non mesuré | 105.0 | 57.1 | 683.4 |
| celestoai__smolvm-172 | 157.3 | 91.3 | 270.1 | 25 | 155.0 | 50.8 | 541.7 |
| pyinfra-dev__pyinfra-1665 | 117.7 | 28.6 | 230.0 | 33 | 115.0 | 73.4 | 398.5 |
| alibaba__opensandbox-816 | 97.2 | 39.0 | 230.0 | 21 | 120.0 | 58.6 | 427.4 |
| zarr-developers__virtualizarr-979 | 139.0 | 23.2 | 525.1 | non mesuré | 115.0 | 75.4 | 700.6 |
| tox-dev__tox-3904 | 69.9 | 28.3 | 225.0 | non mesuré | 245.0 | 104.3 | 536.0 |
| holoviz__param-1117 | 56.3 | 28.5 | 1005.2 | 63 | 125.1 | 80.7 | 1207.2 |
| itsdnns__docsight-437 | 112.1 | 14.8 | 265.0 | 38 | 215.0 | 182.4 | 571.4 |
| schemathesis__schemathesis-3933 | 111.6 | 14.9 | 175.0 | non mesuré | 105.0 | 58.6 | 338.4 |
| tobymao__sqlglot-7457 | 142.1 | 28.6 | 1175.2 | non mesuré | 110.0 | 8.0 | 1353.6 |
| harumiweb__exstruct-113 | 114.1 | 14.8 | 235.0 | 25 | 50.0 | 18.7 | 324.8 |
| pyinfra-dev__pyinfra-1630 | 95.2 | 23.1 | 360.1 | 57 | 275.0 | 232.3 | 695.8 |
| unit8co__darts-3065 | 283.2 | 14.8 | 385.1 | 30 | 125.0 | 79.7 | 568.6 |
| pypsa__pypsa-1653 | 256.1 | 14.8 | 275.0 | 27 | 90.0 | 50.8 | 436.6 |
| meltano__meltano-9950 | 176.2 | 23.1 | 220.0 | 31 | 100.0 | 56.2 | 381.7 |
| ultraplot__ultraplot-696 | 183.7 | 14.8 | 490.1 | 49 | 110.0 | 66.4 | 703.7 |
| psd-tools__psd-tools-593 | 123.6 | 28.5 | 730.1 | non mesuré | 115.0 | 64.0 | 914.9 |
| pypa__build-1027 | 84.2 | 14.9 | 375.1 | 42 | 120.0 | 86.1 | 547.5 |
| agentscope-ai__qwenpaw-3278 | 262.7 | 23.1 | 185.0 | 17 | 95.0 | 49.9 | 357.0 |
| pennylaneai__pennylane-9298 | 171.7 | 14.9 | 740.1 | 66 | 145.0 | 93.4 | 946.9 |
| raullenchai__rapid-mlx-227 | 113.9 | 14.8 | 275.0 | 28 | 105.0 | 59.4 | 421.6 |
| beever-ai__beever-atlas-102 | 241.0 | 41.6 | 480.1 | 62 | 165.0 | 56.0 | 734.2 |
| pandas-dev__pandas-64796 | 1023.2 | 15.2 | 575.4 | non mesuré | 120.0 | 63.1 | 2226.6 |
| sqlfluff__sqlfluff-7622 | 478.6 | 28.5 | 290.0 | 35 | 115.0 | 64.1 | 474.1 |
| geopython__pygeoapi-2338 | 1636.9 | 39.2 | 475.1 | non mesuré | 145.0 | 77.4 | 3439.8 |
| raullenchai__rapid-mlx-228 | 160.0 | 14.9 | 285.0 | non mesuré | 840.1 | 790.1 | 1179.7 |
| azure-samples__azure-search-openai-demo-3025 | 256.7 | 14.8 | — | non mesuré | — | — | 39.1 |
| ucfopen__canvasapi-716 | 427.0 | 23.1 | 155.0 | 11 | 165.0 | 9.6 | 854.6 |
| schemathesis__schemathesis-3778 | 145.8 | 14.9 | 420.1 | non mesuré | 140.0 | 94.0 | 636.6 |
| pycqa__isort-2491 | 86.1 | 28.5 | 920.1 | non mesuré | 140.0 | 14.6 | 1126.2 |
| astronomy-commons__hats-648 | 416.1 | 70.1 | 215.0 | 18 | 155.0 | 61.0 | 467.5 |
| apache__iceberg-python-3295 | 259.9 | 28.5 | 475.1 | non mesuré | 125.0 | 7.7 | 670.1 |
| graphistry__pygraphistry-1277 | 154.9 | 15.0 | 140.0 | non mesuré | 80.0 | 35.3 | 388.6 |
| pandas-dev__pandas-64816 | 209.8 | 14.7 | 715.1 | non mesuré | 165.0 | 22.2 | 940.8 |
| getmoto__moto-9841 | 129.5 | 14.8 | 420.1 | non mesuré | 105.0 | 61.1 | 609.0 |
| oemof__tespy-921 | 192.2 | 14.8 | 735.1 | non mesuré | 175.0 | 131.4 | 958.6 |
| mempalace__mempalace-1004 | 188.9 | 23.1 | 235.0 | 23 | 165.0 | 14.7 | 461.3 |
| dagster-io__dagster-33605 | 989.0 | 41.5 | 230.0 | non mesuré | 135.0 | 60.0 | 1608.2 |
| agronholm__anyio-1134 | 80.8 | 28.5 | 370.1 | 57 | 150.0 | 102.5 | 588.5 |
| tox-dev__tox-3931 | 156.1 | 39.1 | 290.0 | 56 | 145.0 | 18.0 | 511.9 |
| koxudaxi__datamodel-code-generator-3071 | 140.6 | 23.1 | 350.1 | non mesuré | 120.0 | 11.0 | 567.3 |
| astronomy-commons__lsdb-1349 | 503.4 | 117.3 | 630.1 | 76 | 225.0 | 73.5 | 1016.3 |
| tox-dev__tox-3846 | 453.3 | 28.4 | 465.1 | 64 | 125.0 | 17.1 | 650.0 |
| pandas-dev__pandas-64797 | 333.2 | 14.8 | 475.1 | non mesuré | 105.0 | 46.7 | 642.4 |
| delgan__loguru-1451 | 528.6 | 14.7 | 365.1 | non mesuré | 70.0 | 35.1 | 487.1 |
| getmoto__moto-9903 | 187.1 | 23.1 | 210.0 | 30 | 130.0 | 74.0 | 426.6 |
| koxudaxi__datamodel-code-generator-3046 | 309.8 | 28.4 | 670.1 | non mesuré | 120.0 | 11.1 | 876.4 |
| pallets__click-3239 | 118.8 | 14.9 | 535.1 | non mesuré | 110.0 | 8.1 | 692.2 |
| nesquena__hermes-webui-2056 | 217.9 | 14.8 | 275.0 | 19 | 145.0 | 9.5 | 473.7 |
| nesquena__hermes-webui-1818 | 105.2 | 14.8 | 255.0 | non mesuré | 105.0 | 64.5 | 400.4 |
| agronholm__anyio-1121 | 836.6 | 29.3 | 780.1 | non mesuré | 230.1 | 180.1 | 2044.3 |
| pdm-project__pdm-3759 | 193.4 | 23.1 | 155.0 | non mesuré | 335.1 | 286.5 | 562.5 |
| zauberzeug__nicegui-5914 | 716.7 | 86.5 | 270.0 | 16 | 240.0 | 134.5 | 1614.4 |
| pipecat-ai__pipecat-4283 | 599.6 | 23.1 | 305.0 | non mesuré | 120.0 | 69.3 | 496.7 |
| schemathesis__schemathesis-4087 | 178.8 | 23.5 | 425.1 | non mesuré | 65.0 | 21.5 | 565.9 |
| meltano__meltano-9929 | 224.5 | 70.0 | 145.0 | 17 | 500.1 | 458.7 | 782.2 |
| spack__spack-52244 | 223.6 | 14.8 | 205.0 | non mesuré | 125.0 | 75.0 | 387.3 |
| conan-io__conan-19750 | 105.0 | 14.8 | 395.1 | non mesuré | 155.0 | 31.1 | 591.6 |
| astropy__astropy-19438 | 226.2 | 69.9 | 685.1 | non mesuré | 240.1 | 131.8 | 1037.4 |
| zauberzeug__nicegui-5858 | 291.1 | 96.1 | 255.0 | 27 | 315.1 | 23.1 | 749.5 |
| tobymao__sqlglot-7187 | 365.5 | 14.7 | 650.1 | 108 | 90.0 | 8.6 | 793.2 |
| koxudaxi__datamodel-code-generator-3070 | 95.5 | 23.0 | 500.1 | non mesuré | 290.1 | 102.8 | 870.3 |
| cs-si__eodag-2176 | 216.3 | 23.1 | 800.1 | non mesuré | 175.0 | 131.7 | 1037.6 |
| pypa__twine-1309 | 73.4 | 14.8 | 155.0 | 22 | 280.0 | 240.2 | 491.8 |
| genericmappingtools__pygmt-4463 | 841.8 | 125.4 | 980.1 | non mesuré | 155.0 | 48.1 | 2156.6 |
| python-wheel-build__fromager-1124 | 144.3 | 23.0 | 285.0 | non mesuré | 85.0 | 42.5 | 417.5 |
| tobymao__sqlglot-7479 | 132.1 | 23.1 | 305.0 | 61 | 215.0 | 107.2 | 581.7 |
| hkuds__openharness-217 | 122.9 | 14.8 | 180.0 | 23 | 85.0 | 42.8 | 318.2 |
| sqlfluff__sqlfluff-7615 | 150.3 | 23.2 | 175.0 | non mesuré | 115.0 | 68.7 | 353.3 |
| destine-climate-dt__aqua-2768 | 936.7 | 22.9 | 360.1 | 25 | 245.0 | 15.0 | 1796.8 |
| vprusso__toqito-1538 | 174.9 | 23.1 | 200.0 | 17 | 255.1 | 10.9 | 516.1 |
| scikit-learn__scikit-learn-33565 | 363.9 | 14.9 | 340.1 | non mesuré | 240.1 | 68.5 | 697.2 |

## Environnements invalides

- **azure-samples__azure-search-openai-demo-3025** : voir le checkpoint (controle).
