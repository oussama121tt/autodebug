# E4 — A0 (mini-swe-agent) contre A1 (autodebug), tuning.txt, Qwen3.5-9B

> **CHIFFRES PARTIELS, ensemble de développement (tuning.txt) : à ne pas citer comme évaluation.**

## Avancement

- Terminées : **12/20** (environnement valide : 11, dont 8 au sens strict ; invalide : 1).
- Interrompue, à refaire : conan-io__conan-17387.
- À refaire (correctif du harnais) : urllib3__urllib3-3527 (A1 a planté (copie hôte, `.pytest_cache`) ; résultat archivé), conan-io__conan-18676 (commande de test sans repli : 0/4613 avec la référence ; archivé).
- Non lancées : borgbackup__borg-6683, scikit-learn-contrib__imbalanced-learn-1016, construct__construct-1040, tefra__xsdata-902, googleapis__python-storage-267.

## Résolu

- **Règle stricte** (demandée) : patch + test_patch, tous les FAIL_TO_PASS et tous les PASS_TO_PASS passent ; tâches où la référence passe tout.
- **Règle ajustée** : tous les FAIL_TO_PASS, et les PASS_TO_PASS qui passent avec la référence ici ; tâches où la référence passe tous les FAIL_TO_PASS.
- **A0 : évaluations faussées** par un défaut du harnais (diff passé par `strip()`, `git apply` rc 128). Comptées « non mesuré » tant que `python -m uv run python -m eval.e4_reeval_a0` ne les a pas refaites (sans relancer l'agent : les diffs sont dans les checkpoints).

| Mesure | Règle stricte | Règle ajustée |
|---|---|---|
| Tâches | 8 | 11 |
| Résolu A1 | 0/8 = 0 % [Wilson 95 % : 0 ; 32 %] | 0/11 = 0 % [Wilson 95 % : 0 ; 26 %] |
| Résolu A0 (évaluations fiables) | non mesuré (0 tâche) ; non mesuré : 8 | 0/2 = 0 % [Wilson 95 % : 0 ; 66 %] ; non mesuré : 9 |
| McNemar exact A0 seul / A1 seul | 0 paires, 0 / 0, p = 1.0 | 2 paires, 0 / 0, p = 1.0 |

## A1 : reproduction et localisation (tâches à environnement valide)

| Mesure | A1 | BM25 seul |
|---|---|---|
| Reproduction | 3/11 = 27 % [Wilson 95 % : 10 ; 57 %] | — |
| Acc@5 fichier | 3/11 = 27 % [Wilson 95 % : 10 ; 57 %] | 8/11 = 73 % [Wilson 95 % : 43 ; 90 %] |
| Acc@5 fonction | 1/11 = 9 % [Wilson 95 % : 2 ; 38 %] | 4/11 = 36 % [Wilson 95 % : 15 ; 65 %] |

Une tâche non reproduite n'a pas de candidats A1 : elle compte comme un échec de localisation pour A1, pas pour BM25 (même index, même issue).

## Causes d'échec

A1 (première cause) : non reproduit : 6; patch faux : 3; test faux : 2.

A0 (mode principal, hors évaluation) : pas de correctif : 6; patch candidat : 3; pas de patch : 2. Budget de 20 min épuisé : 11/11. Boucles : non mesuré (trajectoires de mini-swe-agent non sauvegardées).

## Par tâche

| Tâche | Env. | A0 résolu | A1 résolu (ajusté) | Repro A1 | Acc@5 fichier A1 / BM25 | Première cause A1 | Mode A0 |
|---|---|---|---|---|---|---|---|
| urllib3__urllib3-3527 | à refaire (correctif du harnais) | | | | | | |
| conan-io__conan-16870 | ajusté (1 P2P exclus) | non | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de patch ; timeout (budget de 20 min épuisé) |
| googleapis__google-auth-library-python-424 | strict | non mesuré | non (non) | non | non / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de correctif (fichiers annexes seulement : scripts, requirements) ; timeout (budget de 20 min épuisé) |
| einsteinpy__einsteinpy-490 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (src/einsteinpy/symbolic/tensor.py) ; timeout (budget de 20 min épuisé) |
| cta-observatory__lstmcpipe-399 | ajusté (1 P2P exclus) | non | non (non) | non | non / oui | test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge) | pas de patch ; timeout (budget de 20 min épuisé) |
| NREL__hescore-hpxml-190 | strict | non mesuré | non (non) | non | non / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) ; timeout (budget de 20 min épuisé) |
| sooperset__mcp-atlassian-407 | strict | non mesuré | non (non) | non | non / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | patch candidat (src/mcp_atlassian/servers/confluence.py) ; timeout (budget de 20 min épuisé) |
| pypsa__pypsa-964 | ajusté (1 P2P exclus) | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | pas de correctif (fichiers annexes seulement : scripts, requirements) ; timeout (budget de 20 min épuisé) |
| scottwernervt__favicon-17 | invalide | — | — (—) | — | — / — | environnement invalide | — |
| deepset-ai__haystack-7681 | strict | non mesuré | non (non) | oui | oui / oui | patch faux (aucun candidat ne passe reproduction + régression) | patch candidat (haystack/components/routers/file_type_router.py) ; timeout (budget de 20 min épuisé) |
| conan-io__conan-18676 | à refaire (correctif du harnais) | | | | | | |
| reata__sqllineage-550 | strict | non mesuré | non (non) | non | non / oui | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) ; timeout (budget de 20 min épuisé) |
| conan-io__conan-3012 | strict | non mesuré | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) ; timeout (budget de 20 min épuisé) |
| datalad__datalad-next-134 | strict | non mesuré | non (non) | non | non / non | non reproduit (test inexécutable : import, nom, syntaxe, exception du test) | pas de correctif (fichiers annexes seulement : scripts, requirements) ; timeout (budget de 20 min épuisé) |
| conan-io__conan-17387 | interrompue, à refaire | | | | | | |
| borgbackup__borg-6683 | non lancée | | | | | | |
| scikit-learn-contrib__imbalanced-learn-1016 | non lancée | | | | | | |
| construct__construct-1040 | non lancée | | | | | | |
| tefra__xsdata-902 | non lancée | | | | | | |
| googleapis__python-storage-267 | non lancée | | | | | | |

## Durées (secondes)

Médianes (environnement valide) : A0 1290 s (n = 11) ; A1 480 s (n = 11) ; tâche entière 2027 s (n = 11). A0 = installation + agent ; A1 = copie hôte + installation + agent ; tâche = pull (si non préchargé) + harnais + A0 + A1 + évaluations. Pull 0 = image déjà présente ou préchargée pendant la tâche précédente.

| Tâche | Pull | Install. harnais | A0 | Appels LLM A0 | A1 | dont reproduce | Tâche |
|---|---|---|---|---|---|---|---|
| conan-io__conan-16870 | 139.3 | 5.5 | 1330.3 | non mesuré | 390.1 | 354.0 | 2909.4 |
| googleapis__google-auth-library-python-424 | 364.9 | 6.5 | 1340.3 | non mesuré | 635.1 | 598.7 | 2026.7 |
| einsteinpy__einsteinpy-490 | 910.0 | 6.6 | 1290.3 | 16 | 1005.3 | 695.3 | 3908.3 |
| cta-observatory__lstmcpipe-399 | 657.6 | 14.7 | 1240.3 | 21 | 480.1 | 436.5 | 1789.5 |
| NREL__hescore-hpxml-190 | 184.8 | 20.2 | 1285.3 | 23 | 1190.3 | 1150.3 | 2544.8 |
| sooperset__mcp-atlassian-407 | 0.0 | 5.6 | 1240.3 | 22 | 450.1 | 410.6 | 1757.8 |
| pypsa__pypsa-964 | 0.0 | 5.6 | 1235.3 | 12 | 930.2 | 171.8 | 2369.3 |
| scottwernervt__favicon-17 | 0.0 | 14.9 | — | non mesuré | — | — | 44.1 |
| deepset-ai__haystack-7681 | 2419.0 | 5.6 | 1310.3 | 30 | 310.1 | 64.2 | 1988.6 |
| reata__sqllineage-550 | 0.0 | 20.7 | 1345.4 | non mesuré | 635.5 | 529.3 | 2053.0 |
| conan-io__conan-3012 | 167.1 | 6.3 | 1330.3 | non mesuré | 370.1 | 335.9 | 1750.9 |
| datalad__datalad-next-134 | 0.0 | 25.6 | 1275.9 | 16 | 465.1 | 414.8 | 1802.8 |

## Environnements invalides

- **scottwernervt__favicon-17** : la spécification épingle pytest==7.0.1, ce qui casse pytest-asyncio de l'image : la suite ne se charge pas.

Diagnostics de la nuit (docs/e1_harnais.md) : lstmcpipe-399 et pypsa-964 dépendent de ressources externes disparues (nom de domaine qui ne se résout plus ; URL en 404) ; urllib3-3527 et conan-16870 perdent 5 et 1 P2P avec la référence. Ces tâches ne sont valides que sous la règle ajustée.

## Correctifs du harnais faits cette nuit

| Correctif | Tâches à refaire |
|---|---|
| `packages: environment.yml` passé à pip (échec d'installation) | aucune (avant E4) |
| `requirements.txt` sans `reqs_path` non écrit | aucune (avant E4) |
| Dossier de `reqs_path` absent (`requirements/base.txt`) | google-auth-424 (refaite) |
| Entrées groupées de `pip_packages` (« pytest pytest-xdist ») | borg-6683 (à refaire) |
| Tâches SWE-bench-Live : lecture, suite complète, réseau pour le harnais seul | les 7 tâches Live (faites ou à refaire) |
| Règle ajustée (P2P en échec avec la référence exclus), en plus de la stricte | lstmcpipe-399, conan-16870 (refaites) |
| Copie hôte d'A1 : caches et noms invalides sous Windows (`.pytest_cache`) | urllib3-3527 (à refaire) |
| Repli sur la commande de test suivante tant qu'aucun test ne passe | conan-18676 (à refaire) |
| **Diff d'A0 passé par `strip()` : `git apply` rc 128 (« corrupt patch »)** | **toutes les évaluations d'A0** : `eval.e4_reeval_a0` (sans relancer l'agent) |
