# Diagnostic du final — analyse EXPLORATOIRE

> **Exploratoire** : décidée après lecture des résultats du final (26/11/2026), non pré-enregistrée.
> Elle ne change ni l'agent ni les résultats, et aucun chiffre ci-dessous n'est un « résolu par
> A1 ». Sources : enregistrements du final, journal des appels au modèle
> (`data/e4/a1_journal.jsonl`) et rejeu dans Podman (`eval/diagnostic_final.py`). Données :
> `eval/results/diagnostic_final/`.

## En bref

- **Aucun bon patch n'a été perdu à la sélection** : 0 des 88 candidats ne résout sa tâche au
  harnais officiel (règles stricte et ajustée). Le blocage est la **génération** des patchs, après
  une reproduction obtenue sur 22 tâches seulement.
- La porte de validation a aussi deux défauts structurels (§ 3), qui n'ont ici coûté aucune
  résolution constatée.

## 1. Entonnoir d'A1 (tâches)

| Étape | Tâches |
|---|---:|
| Environnement valide | 79 |
| Reproduction valide (selon l'agent) | 22 |
| … dont bonne fonction dans le top 5 | 8 |
| Explication produite | 22 |
| Patchs générés | 22 |
| Au moins un patch applicable (SEARCH trouvé une fois) | 20 |
| Au moins un patch qui passe le test de reproduction | 2 |
| Au moins un patch accepté (reproduction **et** régression) | 0 |
| Patch sélectionné | 0 |

La ligne « top 5 » est un indicateur, pas un filtre du pipeline : les étapes suivantes portent sur
les 22 tâches.

## 2. Les 88 candidats (2 tours de 2 par tâche, 62 distincts)

Correction : un premier décompte annonçait 44 candidats ; les enregistrements du final ne gardent
que le dernier tour.

| Raison de rejet (validation de l'agent, rejouée) | Candidats |
|---|---:|
| Test de reproduction en échec | 36 |
| Reproduction en échec **et** nouveaux échecs de régression | 29 |
| SEARCH/REPLACE non applicable (texte absent ou présent plusieurs fois) | 11 |
| Régression seule, uniquement des tests **déjà en échec** avant le patch | 7 |
| Reproduction en échec et tests déjà en échec | 4 |
| Reproduction en échec, régression en échec sans statut lisible | 1 |

Fidélité du rejeu : les **44 verdicts enregistrés** au final (dernier tour) sont retrouvés à
l'identique (44/44). Aucun délai dépassé, aucune erreur d'infrastructure.

Par candidat : code de rejet · FAIL_TO_PASS passés à l'oracle. Codes : A non applicable ; R test de
reproduction en échec ; N nouveaux échecs de régression ; D tests déjà en échec ; ? sans statut
lisible. † : reproduction sans aucune fonction de test (§ 3).

| Tâche | Top 5 | greedy-t0 | sample-t0 | greedy-t1 | sample-t1 |
|---|---|---|---|---|---|
| apache__iceberg-python-3295 | non | R+N · 0/7 | R · 0/7 | R+N · 0/7 | R+N · 0/7 |
| conan-io__conan-19750 | non | D · 0/1 | D · 0/1 | D · 0/1 | R+? · ? |
| destine-climate-dt__aqua-2768 | non | R+D · 0/4 | R+D · 0/4 | R+D · 0/4 | R+D · 0/4 |
| keras-team__keras-22642 | non | R+N · 0/1 | R+N · 0/1 | R+N · 0/1 | R+N · 0/1 |
| koxudaxi__datamodel-code-generator-3046 † | non | R · 0/4 | R · 0/4 | R · 0/4 | A · — |
| koxudaxi__datamodel-code-generator-3070 | non | R · 0/4 | R · 0/4 | R · 0/4 | R · 0/4 |
| koxudaxi__datamodel-code-generator-3071 | non | R · 0/8 | A · — | R · 0/8 | R+N · 0/8 |
| mempalace__mempalace-1004 | oui | D · 1/2 | D · 1/2 | D · 1/2 | D · 1/2 |
| nesquena__hermes-webui-2056 | oui | R · 0/3 | R · 0/3 | R · 0/3 | R · 0/3 |
| pallets__click-3239 | non | R · 0/4 | R · 0/4 | R · 0/4 | R · 0/4 |
| pandas-dev__pandas-64816 † | oui | R · 0/1 | R · 0/1 | R · 0/1 | R+N · 0/1 |
| pycqa__isort-2491 | oui | R · 0/1 | R · 0/1 | R · 0/1 | R+N · 0/1 |
| scikit-learn__scikit-learn-33565 † | non | R · 1/1 | R · 1/1 | R · 1/1 | R · 1/1 |
| tobymao__sqlglot-7187 † | non | A · — | A · — | A · — | A · — |
| tobymao__sqlglot-7457 | non | A · — | A · — | A · — | A · — |
| tobymao__sqlglot-7479 | oui | R · 0/1 | A · — | R · 0/1 | R+N · 0/1 |
| tox-dev__tox-3846 | non | R+N · 0/7 | R+N · 0/7 | R+N · 0/7 | R+N · 0/7 |
| tox-dev__tox-3904 | non | R · 0/2 | R · 0/2 | R · 0/2 | R · 0/2 |
| tox-dev__tox-3931 | non | R+N · 0/1 | R · 0/1 | R+N · 0/1 | R+N · 0/1 |
| ucfopen__canvasapi-716 | oui | R+N · 1/2 | R+N · 1/2 | R+N · 1/2 | R+N · 1/2 |
| vprusso__toqito-1538 | oui | R+N · 14/15 | R+N · 14/15 | R+N · 14/15 | R+N · 1/15 |
| zauberzeug__nicegui-5858 | oui | R+N · 0/2 | R+N · 0/2 | R+N · 0/2 | R · 0/2 |

## 3. Deux défauts structurels de la validation

**a. Tests déjà en échec non déduits (2b).** La régression exige que tous les tests choisis
passent, sans retrancher ceux qui échouaient avant le patch.

| Tâche | Tests en échec avant tout patch | Effet sur les 4 candidats |
|---|---:|---|
| `conan-io__conan-19750` | 2 | 3 rejetés **seulement** pour cela ; 1 échoue aussi à la reproduction |
| `destine-climate-dt__aqua-2768` | 48 | les 4 échouent aussi à la reproduction |
| `mempalace__mempalace-1004` | 14 | les 4 rejetés **seulement** pour cela |

Soit **7 candidats (2 tâches)** que la déduction aurait fait accepter. Aucun des 7 ne résout :
conan 0/1 FAIL_TO_PASS ; mempalace 1/2 et PASS_TO_PASS 26/36. Liste des tests :
`tests_deja_en_echec.json`.

**b. Reproductions impossibles à satisfaire.** 4 des 22 reproductions acceptées sont des scripts
**sans aucune fonction de test**, avec les assertions au niveau du module
(`koxudaxi__datamodel-code-generator-3046`, `pandas-dev__pandas-64816`,
`scikit-learn__scikit-learn-33565`, `tobymao__sqlglot-7187`). Le critère v2 a accepté leur erreur à
la collecte (code 2). Même avec un correctif parfait, pytest ne collecterait aucun test (code 5 par
construction de pytest, non vérifié ici par exécution) : **aucun patch ne pouvait être retenu** sur
ces 4 tâches (16 candidats). Reproductions réellement utilisables : au plus 18 sur 22.

## 4. Note de l'oracle (2c), rapportée à part

Harnais officiel (patch du candidat + `test_patch`), un conteneur neuf par tâche ; la référence y
passe tous les FAIL_TO_PASS sur les 22 tâches.

| FAIL_TO_PASS passés | Candidats |
|---|---:|
| Aucun | 60 |
| Une partie | 12 |
| Tous | 4 |
| Patch non applicable | 11 |
| Suite non exécutée (aucun statut lu) | 1 |

**Résolus : 0/88 (strict), 0/88 (ajusté).** Les 4 candidats qui passent tous les FAIL_TO_PASS sont
ceux de `scikit-learn__scikit-learn-33565` (1/1) : ils cassent 3 des 76 PASS_TO_PASS, que la
référence passe tous. Ensuite : `vprusso__toqito-1538` (14/15).

## 5. A0 (2d)

- **41 exécutions sur 79 s'arrêtent sur un dépassement de contexte** (requête de 32 769 à 35 026
  tokens pour 32 768), après 118 à 1 153 s (médiane 440 s). Leur diff est tout de même récupéré et
  évalué : 21 contiennent un patch candidat, 12 aucun patch, 8 seulement des fichiers annexes.
- Les 38 autres : 28 `RepeatedFormatError`, 10 `Submitted` (11 à 108 appels au modèle, médiane 31).
- **3 tâches résolues** :
  - `apache__iceberg-python-3295` (arrêt sur contexte) : ajoute `__deepcopy__` aux classes `And`,
    `Or` et `Not` ; le diff garde aussi des scripts de travail (`fix_deepcopy.py`, etc.).
  - `containers__ramalama-2487` (arrêt sur contexte) : fusionne les périphériques de tous les
    fichiers CDI au lieu de renvoyer le premier.
  - `sqlfluff__sqlfluff-7622` (`RepeatedFormatError`, 35 appels) : ajoute la définition de l'option
    `prefer_quoted_keyword_style`.
- Le nombre d'appels et les trajectoires des exécutions arrêtées sur le contexte ne sont pas
  enregistrés. Détail par tâche : `a0.json`.

## 6. Limites

- Analyse faite après coup, sur 22 tâches reproduites : descriptive, sans test statistique.
- Rejeu lancé en parallèle de l'entraînement T3' : 5 pauses pour RAM basse et 1 arrêt avec reprise
  (`pauses.jsonl`) ; un garde-fou disque (148,2 Go < 150) l'a arrêté après 12 tâches, puis il a été
  relancé.
- La régression rejouée utilise, pour les 4 candidats d'une tâche, la liste de tests enregistrée
  pour le **dernier** ; l'agent la recalcule par candidat selon les fichiers modifiés.
- Les défauts du § 3 ne sont pas corrigés : l'agent reste celui du tag `gel-agent`.
