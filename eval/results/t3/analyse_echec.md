# T3' — analyse de l'échec (EXPLORATOIRE)

> **Exploratoire.** Écrite le 09/12/2026, **après** lecture du résultat de T3' (règle de succès non
> remplie : 2B + LoRA 5/39 contre 2B de base 6/39, McNemar p = 1,0). Elle ne change ni le résultat
> ni la règle. Aucune nouvelle génération : lecture des fichiers existants, sur CPU.
> Chiffres reproductibles : `python -m eval.t3_analyse_echec` (sortie
> `data/t3_eval/analyse_echec.json`). Classement des essais : docstring du script.

Sources lues : `data/t3_eval/<modele>/{generations,resultats,llm}.jsonl`,
`data/ft/t3_{train,val}.jsonl`, `training/out_t3/{train_report.json,pertes.jsonl}`.

## a. Causes d'échec

Un **essai** est une proposition de test (3 au plus par tâche). Une **tâche** est classée par son
issue : réussite, rejet par le juge 9B, sinon la cause du dernier essai.

**Par tâche (39 par modèle)**

| Issue | 2B base | 2B + LoRA | 9B |
|---|---:|---:|---:|
| Réussite (v2 puis juge) | 6 | 5 | 17 |
| Rejet par le juge 9B (le test passait v2) | 9 | 3 | 7 |
| Réponse mal formée (JSON coupé, aucun test collecté) | 17 | 13 | 1 |
| Erreur d'import ou de syntaxe | 1 | 3 | 4 |
| API privée (refusée par la règle de l'agent) | 4 | 4 | 7 |
| Test qui passe sur le code bogué | 0 | 2 | 3 |
| Test qui échoue pour une autre raison | 2 | 9 | 0 |

**Par essai**

| Cause | 2B base | 2B + LoRA | 9B |
|---|---:|---:|---:|
| Réponse mal formée | 53 | 40 | 5 |
| Erreur d'import ou de syntaxe | 2 | 13 | 10 |
| API privée | 13 | 8 | 20 |
| Passe sur le code bogué | 4 | 7 | 12 |
| Échoue pour une autre raison | 7 | 27 | 3 |
| Passe v2 (soumis au juge) | 15 | 8 | 24 |

Constats :

- **Réponses coupées.** Toutes les réponses invalides s'arrêtent à la limite de **1 500 tokens**
  (2B : 153 appels sur 196 ; LoRA : 120 sur 183 ; 9B : 6 sur 78). La plupart **bouclent** :
  la fin répète le même segment (2B : 139 sur 153 ; LoRA : 105 sur 120 ; 9B : 6 sur 6). Le JSON
  n'est jamais fermé. C'est la première cause d'échec des deux 2B. Le LoRA ne la supprime pas.
- **Le LoRA échoue autrement.** Il produit des sorties valides plus courtes (médiane 117 tokens,
  contre 289 pour la base) et moins de tests qui passent v2 (8 contre 15). Ses tests échouent
  surtout pour des raisons propres au test : fixture absente (13 essais), ImportError (12),
  NameError (8).
- **Fixtures héritées de l'entraînement.** Dans les données d'entraînement, **947 tests attendus
  sur 2 796 (34 %)** sont des fonctions avec arguments (des fixtures du dépôt d'origine,
  `conftest.py`), et aucun ne définit lui-même sa fixture ni un `parametrize`. Le LoRA reproduit
  ce motif dans **22 de ses 63 sorties valides (35 %)**, contre 1 sur 43 pour la base et 1 sur 72
  pour le 9B. Hors de leur dépôt, ces arguments font échouer le test (« fixture not found »).
  Lien plausible, non démontré.
- **Juge.** Parmi les tests qui passent v2, le juge 9B en rejette 9 sur 15 pour la base, 3 sur 8
  pour le LoRA et 7 sur 24 pour le 9B.

## b. Longueur des prompts

Tokens comptés par llama-server pour chaque appel du nœud `reproduce` de dev_easy (essais et
relances compris, gabarit de discussion inclus). Pour l'entraînement : comptes de
`build_t3_data.py` (tokeniseur du 2B).

| | Appels ou exemples | Médiane | p90 | Max | Prompt > 4 096 | Prompt + sortie > 4 096 |
|---|---:|---:|---:|---:|---:|---:|
| Entraînement (`t3_train`) | 2 796 | 1 802 | 2 410 | 5 843 | — | 14 (exclus de l'entraînement) |
| Validation (`t3_val`) | 204 | 1 799 | 2 311 | 4 186 | — | 1 (exclu) |
| dev_easy, 2B base | 196 | 2 923 | 5 499 | 8 058 | **68 (35 %)** | 114 (avec 1 500 en sortie) |
| dev_easy, 2B + LoRA | 183 | 2 679 | 5 272 | 7 608 | **57 (31 %)** | 96 |
| dev_easy, 9B | 78 | 2 167 | 4 312 | 5 855 | 10 (13 %) | 18 |

- L'entraînement s'est fait sur **4 096 tokens au plus** (prompt + réponse). Il n'a jamais vu de
  prompt aussi long qu'une bonne part de ceux de dev_easy : environ un tiers des appels des 2B
  dépasse 4 096 tokens de prompt.
- Les appels des 2B sont plus longs que ceux du 9B parce qu'ils relancent davantage : chaque
  relance ajoute le retour d'erreur au prompt. Le premier prompt d'une tâche est le même pour les
  trois modèles.
- Les réponses attendues à l'entraînement font au plus 1 183 tokens (médiane 200), aucune
  n'atteint 1 500. Le modèle n'a donc pas appris à produire des réponses longues, mais il ne les
  évite pas pour autant (boucles, § a).

## c. Écart de domaine

| | SWE-smith (synthétique) | SWE-rebench (réel) |
|---|---:|---:|
| Entraînement | 1 886 (67 %) | 910 (33 %) |
| Validation | 114 (56 %) | 90 (44 %) |
| dev_easy (évaluation) | 0 | 39 (100 %) |

- **Deux tiers de l'entraînement** viennent de bugs synthétiques (SWE-smith) ; l'évaluation ne
  porte que sur des bugs réels (SWE-rebench).
- **Perte de validation par source : non mesuré.** `pertes.jsonl` et `train_report.json` ne
  donnent que la perte globale (1,339 au départ, 1,072 au meilleur point, pas 87 ; arrêt anticipé
  au pas 174 sur 348). La mesurer demanderait une nouvelle passe du modèle, hors du cadre de
  cette analyse.

## d. Deux exemples côte à côte

**`Lucas-C__pre-commit-hooks-98`**

| | Base | LoRA | 9B |
|---|---|---|---|
| Issue | test v2, **rejeté par le juge** | **3 réponses coupées** à 1 500 tokens | **réussite** (1er essai) |
| Essai 1 | 1 795 caractères : un test qui attend les deux mises à jour en une seule exécution | aucune sortie exploitable | 585 caractères, un seul import, un appel, une assertion |

Début et fin de la réponse du LoRA (essai 1) :

```
from pre_commit_hooks.insert_license import main as insert_license
from pre_commit_hooks.insert_license import LicenseInfo
from pre_commit_hooks.insert_license import find_license_header_index
...
from pre_commit_hooks.insert_license import get_license_info as get_license_info41
from pre_commit_hooks.insert_license import try_update_year_range as try_update_year_range41
```

**`macbre__sql-metadata-387`**

| | Base | LoRA | 9B |
|---|---|---|---|
| Issue | **réussite** (1er essai) | échec : **fixture `query` absente**, 3 essais | **réussite** (1er essai) |

```python
# Base (essai 1, v2 + juge OK)
def test_limit_and_offset_bug():
    result = get_query_limit_and_offset("SELECT count(*) FROM aa WHERE ... LIMIT 50 OFFSET 1000")
    assert result == (50, 1000), f"Expected (50, 1000) but got {result}"


# LoRA (essai 1, « fixture 'query' not found »)
def test_limit_and_offset(query):
    assert get_query_limit_and_offset(query) == (50, 1000)
```

Le test du 9B est presque identique à celui de la base.

## Limites

- Exploratoire et a posteriori. Les catégories sont définies ici (script versionné) et ne
  faisaient pas partie du protocole.
- 39 tâches par modèle : les comptes par catégorie sont petits et aucun test n'est fait.
- Une tâche est classée par son dernier essai ; ses essais précédents peuvent avoir échoué
  autrement (le tableau par essai les montre).
- Les liens proposés (troncature et boucles, fixtures apprises, prompts plus longs qu'à
  l'entraînement, domaine synthétique) sont des hypothèses compatibles avec les fichiers. Ils ne
  sont pas démontrés : aucune expérience contrôlée n'a été faite.
