# F4 — A1 (F3 = secours,fenetres,repro, Qwen3.5-9B) sur dev_easy.txt ; A0 si lancé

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
| Reproduction | 14/25 = 56 % [Wilson 95 % : 37 ; 73 %] | — |
| Acc@5 fichier | 19/25 = 76 % [Wilson 95 % : 57 ; 89 %] | 19/25 = 76 % [Wilson 95 % : 57 ; 89 %] |
| Acc@5 fonction | 11/25 = 44 % [Wilson 95 % : 27 ; 63 %] | 9/25 = 36 % [Wilson 95 % : 20 ; 55 %] |

Une tâche non reproduite a des candidats seulement avec la correction « secours » (liste tirée de l'issue, sans exécuter de test).

## Causes d'échec

A1 (première cause) : patch faux : 10; test faux : 6; non reproduit : 5; localisation ratée : 3; résolu : 1.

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
| palantir__python-jsonrpc-server-37 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de patch |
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

Médianes (environnement valide) : A0 non mesuré ; A1 115 s (n = 25) ; tâche entière 174 s (n = 25). A0 = installation + agent ; A1 = copie hôte + installation + agent ; tâche = pull (si non préchargé) + harnais + A0 + A1 + évaluations. Pull 0 = image déjà présente ou préchargée pendant la tâche précédente.

| Tâche | Pull | Install. harnais | A0 | Appels LLM A0 | A1 | dont reproduce | Tâche |
|---|---|---|---|---|---|---|---|
| Delgan__loguru-1306 | 0.0 | 15.5 | — | non mesuré | — | — | 26.1 |
| Lucas-C__pre-commit-hooks-98 | 0.0 | 25.7 | — | non mesuré | 120.0 | 9.2 | 173.7 |
| NREL__hescore-hpxml-117 | 0.0 | 15.3 | — | non mesuré | — | — | 25.8 |
| PMEAL__porespy-809 | 0.0 | 106.8 | — | non mesuré | 115.0 | 27.7 | 328.9 |
| alanmcruickshank__sqlfluff-262 | 0.0 | 17.9 | — | non mesuré | — | — | 28.5 |
| astanin__python-tabulate-139 | 0.0 | 6.5 | — | non mesuré | 115.0 | 6.3 | 146.3 |
| astanin__python-tabulate-76 | 0.0 | 6.5 | — | non mesuré | 100.0 | 8.6 | 131.6 |
| canonical__charmcraft-1365 | 0.0 | 14.9 | — | non mesuré | 75.0 | 44.3 | 119.0 |
| childsish__dynamic-yaml-31 | 0.0 | 6.6 | — | non mesuré | 65.0 | 35.4 | 96.3 |
| cloud-custodian__cloud-custodian-5472 | 0.0 | 29.4 | — | non mesuré | — | — | 39.9 |
| dhatim__python-license-check-75 | 0.0 | 16.9 | — | non mesuré | 110.0 | 15.6 | 159.4 |
| dropbox__stone-131 | 0.0 | 7.7 | — | non mesuré | 65.0 | 31.4 | 101.8 |
| fsspec__filesystem_spec-1622 | 0.0 | 15.3 | — | non mesuré | — | — | 25.8 |
| googleapis__python-storage-382 | 0.0 | 7.5 | — | non mesuré | 100.0 | 65.6 | 132.9 |
| hgrecco__pint-1087 | 0.0 | 6.4 | — | non mesuré | 115.0 | 7.5 | 147.2 |
| hhm970__c10-games-tracker-project-161 | 0.0 | 47.4 | — | non mesuré | 115.0 | 34.6 | 201.5 |
| iris-hep__func_adl-41 | 0.0 | 15.4 | — | non mesuré | — | — | 26.1 |
| jdb78__pytorch-forecasting-1577 | 0.0 | 60.8 | — | non mesuré | 205.0 | 36.3 | 317.7 |
| juju__python-libjuju-497 | 0.0 | 15.0 | — | non mesuré | 90.0 | 39.1 | 185.9 |
| lark-parser__lark-1013 | 0.0 | 50.1 | — | non mesuré | 140.0 | 64.5 | 215.8 |
| lincc-frameworks__nested-pandas-190 | 0.0 | 55.4 | — | non mesuré | 155.0 | 72.2 | 235.7 |
| macbre__sql-metadata-387 | 0.0 | 17.8 | — | non mesuré | — | — | 28.4 |
| nipreps__nibabies-351 | 0.0 | 42.8 | — | non mesuré | — | — | 53.5 |
| numba__numba-5527 | 0.0 | 15.5 | — | non mesuré | — | — | 26.3 |
| optuna__optuna-3545 | 0.0 | 6.4 | — | non mesuré | 95.0 | 52.6 | 127.6 |
| ownaginatious__mixpanel-jql-18 | 0.0 | 28.4 | — | non mesuré | — | — | 60.2 |
| palantir__python-jsonrpc-server-37 | 0.0 | 7.8 | — | non mesuré | 190.0 | 39.6 | 227.7 |
| pydicom__pydicom-1256 | 0.0 | 36.6 | — | non mesuré | 120.0 | 66.8 | 188.3 |
| pyvista__pyvista-6060 | 0.0 | 6.5 | — | non mesuré | — | — | 158.7 |
| reframe-hpc__reframe-2581 | 0.0 | 22.9 | — | non mesuré | — | — | 55.2 |
| simonsobs__ocs-332 | 0.0 | 55.1 | — | non mesuré | — | — | 65.9 |
| spdx__tools-python-719 | 0.0 | 6.5 | — | non mesuré | 95.0 | 18.0 | 127.0 |
| tobymao__sqlglot-1340 | 0.0 | 6.4 | — | non mesuré | 155.0 | 6.8 | 187.5 |
| tobymao__sqlglot-4197 | 0.0 | 20.3 | — | non mesuré | 100.0 | 48.1 | 149.7 |
| tobymao__sqlglot-4533 | 0.0 | 20.4 | — | non mesuré | 190.0 | 7.8 | 253.5 |
| tophat__syrupy-710 | 0.0 | 15.4 | — | non mesuré | — | — | 26.1 |
| ttu__ruuvitag-sensor-41 | 0.0 | 8.1 | — | non mesuré | 130.0 | 12.6 | 167.8 |
| ucfopen__canvasapi-191 | 0.0 | 6.6 | — | non mesuré | — | — | 31.8 |
| ucfopen__canvasapi-228 | 0.0 | 6.5 | — | non mesuré | 165.0 | 7.9 | 197.1 |
| zalando-stups__senza-397 | 0.0 | 22.5 | — | non mesuré | 130.0 | 11.4 | 184.5 |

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
