# F4 — A1 (F3 = secours,fenetres, Qwen3.5-9B) sur dev_easy.txt ; A0 si lancé

> **ENSEMBLE DE DÉVELOPPEMENT (dev_easy.txt, 40 tâches faciles de SWE-rebench) : chiffres de réglage, à ne pas citer comme évaluation.**

## Avancement

- Terminées : **40/40** (environnement valide : 25, dont 25 au sens strict ; invalide : 15).
- Interrompue, à refaire : conan-io__conan-17387.
- À refaire (correctif du harnais) : aucune.
- Non lancées : aucune.

## Résolu

- **Règle stricte** (demandée) : patch + test_patch, tous les FAIL_TO_PASS et tous les PASS_TO_PASS passent ; tâches où la référence passe tout.
- **Règle ajustée** : tous les FAIL_TO_PASS, et les PASS_TO_PASS qui passent avec la référence ici ; tâches où la référence passe tous les FAIL_TO_PASS.

| Mesure | Règle stricte | Règle ajustée |
|---|---|---|
| Tâches | 25 | 25 |
| Résolu A1 | 1/25 = 4 % [Wilson 95 % : 1 ; 20 %] | 1/25 = 4 % [Wilson 95 % : 1 ; 20 %] |
| Résolu A0 (évaluations fiables) | non mesuré (0 tâche) ; non mesuré : 25 | non mesuré (0 tâche) ; non mesuré : 25 |
| McNemar exact A0 seul / A1 seul | 0 paires, 0 / 0, p = 1.0 | 0 paires, 0 / 0, p = 1.0 |

## A1 : reproduction et localisation (tâches à environnement valide)

| Mesure | A1 | BM25 seul |
|---|---|---|
| Reproduction | 13/25 = 52 % [Wilson 95 % : 33 ; 70 %] | — |
| Acc@5 fichier | 19/25 = 76 % [Wilson 95 % : 57 ; 89 %] | 19/25 = 76 % [Wilson 95 % : 57 ; 89 %] |
| Acc@5 fonction | 11/25 = 44 % [Wilson 95 % : 27 ; 63 %] | 9/25 = 36 % [Wilson 95 % : 20 ; 55 %] |

Une tâche non reproduite a des candidats seulement avec la correction « secours » (liste tirée de l'issue, sans exécuter de test).

## Causes d'échec

A1 (première cause) : patch faux : 9; test faux : 7; non reproduit : 5; localisation ratée : 3; résolu : 1.

A0 (mode principal, hors évaluation) : pas de patch : 25. Budget de 20 min épuisé : 0/25. Boucles : non mesuré (trajectoires de mini-swe-agent non sauvegardées).

## Par tâche

| Tâche | Env. | A0 résolu | A1 résolu (ajusté) | Repro A1 | Acc@5 fichier A1 / BM25 | Première cause A1 | Mode A0 |
|---|---|---|---|---|---|---|---|
| Delgan__loguru-1306 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| Lucas-C__pre-commit-hooks-98 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| NREL__hescore-hpxml-117 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| PMEAL__porespy-809 | strict | non mesuré | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| alanmcruickshank__sqlfluff-262 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| astanin__python-tabulate-139 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| astanin__python-tabulate-76 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| canonical__charmcraft-1365 | strict | non mesuré | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| childsish__dynamic-yaml-31 | strict | non mesuré | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| cloud-custodian__cloud-custodian-5472 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| dhatim__python-license-check-75 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| dropbox__stone-131 | strict | non mesuré | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| fsspec__filesystem_spec-1622 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| googleapis__python-storage-382 | strict | non mesuré | non (non) | non | oui / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| hgrecco__pint-1087 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| hhm970__c10-games-tracker-project-161 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (retenu, mais tests cachés en échec) | pas de patch |
| iris-hep__func_adl-41 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| jdb78__pytorch-forecasting-1577 | strict | non mesuré | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | pas de patch |
| juju__python-libjuju-497 | strict | non mesuré | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| lark-parser__lark-1013 | strict | non mesuré | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| lincc-frameworks__nested-pandas-190 | strict | non mesuré | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| macbre__sql-metadata-387 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| nipreps__nibabies-351 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| numba__numba-5527 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| optuna__optuna-3545 | strict | non mesuré | non (non) | non | non / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| ownaginatious__mixpanel-jql-18 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| palantir__python-jsonrpc-server-37 | strict | non mesuré | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| pydicom__pydicom-1256 | strict | non mesuré | non (non) | non | oui / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch |
| pyvista__pyvista-6060 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| reframe-hpc__reframe-2581 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| simonsobs__ocs-332 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| spdx__tools-python-719 | strict | non mesuré | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | pas de patch |
| tobymao__sqlglot-1340 | strict | non mesuré | non (non) | oui | non / non | localisation ratée (fichier de référence hors top-5) | pas de patch |
| tobymao__sqlglot-4197 | strict | non mesuré | non (non) | non | oui / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch |
| tobymao__sqlglot-4533 | strict | non mesuré | oui (oui) | oui | non / non | résolu | pas de patch |
| tophat__syrupy-710 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| ttu__ruuvitag-sensor-41 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| ucfopen__canvasapi-191 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| ucfopen__canvasapi-228 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
| zalando-stups__senza-397 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |

## Durées (secondes)

Médianes (environnement valide) : A0 non mesuré ; A1 125 s (n = 25) ; tâche entière 367 s (n = 25). A0 = installation + agent ; A1 = copie hôte + installation + agent ; tâche = pull (si non préchargé) + harnais + A0 + A1 + évaluations. Pull 0 = image déjà présente ou préchargée pendant la tâche précédente.

| Tâche | Pull | Install. harnais | A0 | Appels LLM A0 | A1 | dont reproduce | Tâche |
|---|---|---|---|---|---|---|---|
| Delgan__loguru-1306 | 458.1 | 16.3 | — | non mesuré | — | — | 485.4 |
| Lucas-C__pre-commit-hooks-98 | 204.6 | 30.9 | — | non mesuré | 135.0 | 9.2 | 427.0 |
| NREL__hescore-hpxml-117 | 366.2 | 15.5 | — | non mesuré | — | — | 142.6 |
| PMEAL__porespy-809 | 1472.7 | 70.8 | — | non mesuré | 110.0 | 27.0 | 1723.1 |
| alanmcruickshank__sqlfluff-262 | 372.3 | 16.9 | — | non mesuré | — | — | 123.7 |
| astanin__python-tabulate-139 | 149.3 | 6.4 | — | non mesuré | 110.0 | 6.3 | 263.1 |
| astanin__python-tabulate-76 | 316.8 | 6.3 | — | non mesuré | 165.0 | 8.2 | 371.3 |
| canonical__charmcraft-1365 | 176.8 | 6.4 | — | non mesuré | 75.0 | 44.1 | 106.7 |
| childsish__dynamic-yaml-31 | 328.7 | 6.4 | — | non mesuré | 65.0 | 33.7 | 317.8 |
| cloud-custodian__cloud-custodian-5472 | 233.6 | 34.7 | — | non mesuré | — | — | 182.6 |
| dhatim__python-license-check-75 | 331.4 | 21.9 | — | non mesuré | 95.0 | 13.9 | 434.3 |
| dropbox__stone-131 | 194.3 | 7.4 | — | non mesuré | 65.0 | 31.4 | 146.8 |
| fsspec__filesystem_spec-1622 | 186.4 | 15.2 | — | non mesuré | — | — | 111.5 |
| googleapis__python-storage-382 | 145.0 | 6.3 | — | non mesuré | 95.0 | 63.5 | 245.6 |
| hgrecco__pint-1087 | 170.6 | 6.4 | — | non mesuré | 105.0 | 7.1 | 180.4 |
| hhm970__c10-games-tracker-project-161 | 263.7 | 47.0 | — | non mesuré | 130.0 | 32.2 | 342.3 |
| iris-hep__func_adl-41 | 174.8 | 15.2 | — | non mesuré | — | — | 25.6 |
| jdb78__pytorch-forecasting-1577 | 3237.0 | 41.8 | — | non mesuré | 190.0 | 26.4 | 3477.6 |
| juju__python-libjuju-497 | 193.8 | 6.4 | — | non mesuré | 80.0 | 35.3 | 113.6 |
| lark-parser__lark-1013 | 363.8 | 47.0 | — | non mesuré | 130.0 | 60.3 | 452.0 |
| lincc-frameworks__nested-pandas-190 | 354.7 | 49.4 | — | non mesuré | 140.0 | 71.0 | 366.8 |
| macbre__sql-metadata-387 | 345.1 | 17.1 | — | non mesuré | — | — | 158.6 |
| nipreps__nibabies-351 | 459.9 | 34.5 | — | non mesuré | — | — | 478.2 |
| numba__numba-5527 | 232.2 | 15.3 | — | non mesuré | — | — | 212.9 |
| optuna__optuna-3545 | 192.4 | 6.3 | — | non mesuré | 95.0 | 50.2 | 294.1 |
| ownaginatious__mixpanel-jql-18 | 313.3 | 27.6 | — | non mesuré | — | — | 243.8 |
| palantir__python-jsonrpc-server-37 | 208.4 | 7.5 | — | non mesuré | 125.0 | 92.2 | 310.6 |
| pydicom__pydicom-1256 | 284.3 | 25.5 | — | non mesuré | 125.0 | 63.8 | 304.7 |
| pyvista__pyvista-6060 | 967.3 | 6.5 | — | non mesuré | — | — | 937.1 |
| reframe-hpc__reframe-2581 | 230.4 | 33.5 | — | non mesuré | — | — | 143.5 |
| simonsobs__ocs-332 | 354.9 | 63.2 | — | non mesuré | — | — | 364.4 |
| spdx__tools-python-719 | 154.2 | 6.4 | — | non mesuré | 100.0 | 17.5 | 212.3 |
| tobymao__sqlglot-1340 | 902.7 | 6.5 | — | non mesuré | 175.0 | 7.1 | 979.7 |
| tobymao__sqlglot-4197 | 538.1 | 31.7 | — | non mesuré | 370.0 | 48.1 | 760.3 |
| tobymao__sqlglot-4533 | 576.5 | 20.4 | — | non mesuré | 210.0 | 8.0 | 418.8 |
| tophat__syrupy-710 | 499.9 | 60.9 | — | non mesuré | — | — | 297.6 |
| ttu__ruuvitag-sensor-41 | 850.5 | 33.8 | — | non mesuré | 150.0 | 12.5 | 994.6 |
| ucfopen__canvasapi-191 | 418.1 | 6.4 | — | non mesuré | — | — | 233.8 |
| ucfopen__canvasapi-228 | 331.5 | 20.2 | — | non mesuré | 180.0 | 8.0 | 528.4 |
| zalando-stups__senza-397 | 681.3 | 199.9 | — | non mesuré | 195.0 | 11.4 | 875.9 |

## Environnements invalides

- **Delgan__loguru-1306** : voir le checkpoint (controle).
- **NREL__hescore-hpxml-117** : voir le checkpoint (controle).
- **alanmcruickshank__sqlfluff-262** : voir le checkpoint (controle).
- **cloud-custodian__cloud-custodian-5472** : voir le checkpoint (controle).
- **fsspec__filesystem_spec-1622** : voir le checkpoint (controle).
- **iris-hep__func_adl-41** : voir le checkpoint (controle).
- **macbre__sql-metadata-387** : voir le checkpoint (controle).
- **nipreps__nibabies-351** : voir le checkpoint (controle).
- **numba__numba-5527** : voir le checkpoint (controle).
- **ownaginatious__mixpanel-jql-18** : voir le checkpoint (controle).
- **pyvista__pyvista-6060** : voir le checkpoint (controle).
- **reframe-hpc__reframe-2581** : voir le checkpoint (controle).
- **simonsobs__ocs-332** : voir le checkpoint (controle).
- **tophat__syrupy-710** : voir le checkpoint (controle).
- **ucfopen__canvasapi-191** : voir le checkpoint (controle).
