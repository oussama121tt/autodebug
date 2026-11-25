# Validation du harnais corrigé sur dev_easy (sans LLM)

Critère de validité : tous les FAIL_TO_PASS passent avec le patch de référence ET aucun
ne passe sans patch (PASS_TO_PASS en échec avec la référence exclus ; « strict » : aucun
à exclure).

dev_easy a tourné avec l'ancienne installation, le final tourne avec la nouvelle : les
taux d'environnements valides des deux ne sont pas directement comparables.

- tâches mesurées : 40/40
- valides : 35 (règle stricte : 34)
- taux d'invalides : 12% (seuil visé : 15%)
- récupérées (invalides avec l'ancien harnais) : 12
- nouvelles invalides (valides avec l'ancien harnais) : 2

| Tâche | Avant | Après | Référence F2P | Référence P2P | F2P sans patch | Raison |
|---|---|---|---|---|---|---|
| Delgan__loguru-1306 | invalide | valide | 10/10 | 44/44 | 0 |  |
| NREL__hescore-hpxml-117 | invalide | valide | 1/1 | 135/135 | 0 |  |
| alanmcruickshank__sqlfluff-262 | invalide | invalide | 1/1 | 16/16 | 1 |  |
| cloud-custodian__cloud-custodian-5472 | invalide | valide | 1/1 | 73/73 | 0 |  |
| fsspec__filesystem_spec-1622 | invalide | valide | 1/1 | 60/60 | 0 |  |
| iris-hep__func_adl-41 | invalide | valide | 1/1 | 5/5 | 0 |  |
| macbre__sql-metadata-387 | invalide | valide | 1/1 | 4/4 | 0 |  |
| nipreps__nibabies-351 | invalide | valide | 5/5 | 0/0 | 0 |  |
| numba__numba-5527 | invalide | valide | 1/1 | 16/16 | 0 |  |
| ownaginatious__mixpanel-jql-18 | invalide | valide | 2/2 | 5/5 | 0 |  |
| pyvista__pyvista-6060 | invalide | invalide | 1/1 | 519/525 | 1 |  |
| reframe-hpc__reframe-2581 | invalide | valide | 4/4 | 48/48 | 0 |  |
| simonsobs__ocs-332 | invalide | valide | 1/1 | 42/42 | 0 |  |
| tophat__syrupy-710 | invalide | invalide | 1/1 | 0/0 | 1 |  |
| ucfopen__canvasapi-191 | invalide | valide | 1/1 | 215/215 | 0 |  |
| Lucas-C__pre-commit-hooks-98 | valide | valide | 1/1 | 381/381 | 0 |  |
| PMEAL__porespy-809 | valide | valide | 2/2 | 18/18 | 0 |  |
| astanin__python-tabulate-139 | valide | valide | 1/1 | 107/107 | 0 |  |
| astanin__python-tabulate-76 | valide | valide | 6/6 | 119/119 | 0 |  |
| canonical__charmcraft-1365 | valide | valide | 1/1 | 32/32 | 0 |  |
| childsish__dynamic-yaml-31 | valide | valide | 1/1 | 2/2 | 0 |  |
| dhatim__python-license-check-75 | valide | valide | 1/1 | 3/4 | 0 |  |
| dropbox__stone-131 | valide | valide | 3/3 | 9/9 | 0 |  |
| googleapis__python-storage-382 | valide | valide | 12/12 | 65/65 | 0 |  |
| hgrecco__pint-1087 | valide | valide | 1/1 | 149/149 | 0 |  |
| hhm970__c10-games-tracker-project-161 | valide | valide | 3/3 | 1/1 | 0 |  |
| jdb78__pytorch-forecasting-1577 | valide | valide | 1/1 | 1/1 | 0 |  |
| juju__python-libjuju-497 | valide | valide | 1/1 | 56/56 | 0 |  |
| lark-parser__lark-1013 | valide | valide | 1/1 | 16/16 | 0 |  |
| lincc-frameworks__nested-pandas-190 | valide | valide | 1/1 | 26/26 | 0 |  |
| optuna__optuna-3545 | valide | valide | 1/1 | 8/8 | 0 |  |
| palantir__python-jsonrpc-server-37 | valide | valide | 1/1 | 26/26 | 0 |  |
| pydicom__pydicom-1256 | valide | valide | 1/1 | 22/22 | 0 |  |
| spdx__tools-python-719 | valide | valide | 1/1 | 4/4 | 0 |  |
| tobymao__sqlglot-1340 | valide | valide | 1/1 | 5/5 | 0 |  |
| tobymao__sqlglot-4197 | valide | valide | 2/2 | 7/7 | 0 |  |
| tobymao__sqlglot-4533 | valide | valide | 1/1 | 38/38 | 0 |  |
| ttu__ruuvitag-sensor-41 | valide | invalide | 2/2 | 13/13 | 1 |  |
| ucfopen__canvasapi-228 | valide | valide | 2/2 | 43/43 | 0 |  |
| zalando-stups__senza-397 | valide | invalide | 2/2 | 4/4 | 1 |  |
