# Diagnostic du pilote synth60 (9B GPU) : pourquoi 0/15 ?

> **Décisions (21 novembre 2026).**
> - synth60 est classé « pilote défectueux » : 7 issues sur 15 sont incohérentes (générateur d'issues). On n'investit plus dessus.
> - **Hypothèse 1 refusée** : valider le test de reproduction sur le code d'origine revient à utiliser la solution
>   (le code d'origine contient le correctif), ce qui est impossible sur un vrai bug. Ne pas l'implémenter.
>   Les hypothèses 2 et 3 restent possibles, à évaluer sur tuning.txt.

Date : 21 novembre 2026. Source : artefacts du run 9B (`eval/results/l3_9b_gpu/`, journal LLM, répertoires
de travail). **Aucun nouvel appel LLM, aucune correction implémentée.** synth60 sert à évaluer, pas à régler.

## Méthode

Script : `data/diag_synth60.py` (lecture seule ; sortie brute `data/diag/diag_synth60.json`).

- **Attribution** : chaque ligne du journal est rattachée à son cas par le texte complet de l'issue (sinon au
  cas courant). Les cas 006 et 007 partagent la même tête d'issue : l'attribution prend le texte complet.
- **a.** Le dernier test `reproduce` de chaque cas (celui retenu quand `reproduit = oui`) est exécuté avec le
  Python de la venv boltons, dans une copie du dépôt propre (commit `d31d821`) et dans une copie du répertoire
  muté. « passe sur origine » = code de sortie 0.
- **b.** Rang de la fonction mutée dans la localisation finale (`rang_pipeline`, fichier `child.json`).
  « absent de la liste » = la fonction n'apparaît pas parmi les candidats.
- **c.** Les édits SEARCH/REPLACE de `generate_patches` sont examinés. « touche la fonction » = le texte
  recherché tombe dans les lignes de la fonction mutée (AST). « inverse » = le texte recherché contient la
  ligne mutée et le remplacement contient la ligne d'origine (`reference_patch`).
- **d.** Lecture manuelle des 15 issues. **Claire** : symptôme observable par l'API publique, valeur cohérente
  avec le dépôt d'origine. **Ambiguë** : contexte manquant (contenu d'un objet, nom de méthode, valeur tronquée).
  **Incohérente ou hors API** : la valeur attendue ou l'appel ne correspondent pas au code d'origine.

Le critère (d) est une appréciation, pas une mesure. Il est donné cas par cas ci-dessous.

## Tableau par cas

| cas | fonction (opérateur) | reproduit | test sur origine | test sur muté | rang pipeline | rang BM25 | patch touche la fonction | patch = inverse | issue (d) | première cause |
|---|---|---|---|---|---|---|---|---|---|---|
| boltons-001 | LRI.update (comparaison) | oui | rc 1 | rc 1 | absent de la liste | 19 | non | non | incohérente : la valeur attendue (2) n'est pas celle du dépôt d'origine (0) | test faux (reproduit à tort : échec sur le dépôt d'origine) |
| boltons-002 | Stats._calc_variance (constante) | non | rc 0 | rc 0 | absent de la liste | - | non | non | incohérente : round(0.0, 2) attendu 5.77 | non reproduit : le test ne détecte pas la mutation |
| boltons-003 | ThresholdCounter.update (comparaison) | oui | rc 1 | rc 1 | absent de la liste | - | non | non | ambiguë : get(1) sans contexte sur le contenu | test faux (reproduit à tort : échec sur le dépôt d'origine) |
| boltons-004 | FilePerms._FilePermProperty.__get__ (comparaison) | oui | rc 1 | rc 1 | 4 | 4 | oui | oui | ambiguë : repr tronquée (« ... ») dans la valeur attendue | test faux (reproduit à tort : échec sur le dépôt d'origine) |
| boltons-005 | Stats._calc_kurtosis (comparaison) | non | rc 2 | rc 2 | absent de la liste | - | non | non | incohérente : round(0.0, 1) attendu 1.9 | test faux (non reproduit, test en échec ou erreur sur le dépôt d'origine) |
| boltons-006 | Stats._calc_pearson_type (constante) | oui | rc 1 | rc 1 | absent de la liste | 6 | non | non | ambiguë : méthode non nommée, Stats(...) renvoie un objet | test faux (reproduit à tort : échec sur le dépôt d'origine) |
| boltons-007 | Stats.__init__ (constante) | oui | rc 1 | rc 1 | absent de la liste | 17 | oui | non | ambiguë : même issue que boltons-006 | test faux (reproduit à tort : échec sur le dépôt d'origine) |
| boltons-008 | Stats._calc_mode (constante) | non | rc 1 | rc 1 | absent de la liste | - | non | non | ambiguë : méthode non nommée, Stats(...) renvoie un objet | test faux (non reproduit, test en échec ou erreur sur le dépôt d'origine) |
| boltons-009 | _all_types (comparaison) | non | rc 0 | rc 0 | absent de la liste | - | non | non | incohérente : len([]) attendu une liste de types (interne) | non reproduit : le test ne détecte pas la mutation |
| boltons-010 | FunctionBuilder.get_invocation_str (bool) | non | rc 2 | rc 2 | absent de la liste | - | non | non | hors API publique : objets de test internes | test faux (non reproduit, test en échec ou erreur sur le dépôt d'origine) |
| boltons-011 | floor (comparaison) | non | rc 0 | rc 0 | absent de la liste | - | non | non | incohérente : max() attribué à floor() | non reproduit : le test ne détecte pas la mutation |
| boltons-012 | FilePerms._FilePermProperty.__set__ (comparaison) | oui | rc 0 | rc 1 | absent de la liste | 11 | non | non | incohérente : int(FilePerms) attendu une chaîne | localisation ratée |
| boltons-013 | IndexedSet._cull (borne) | oui | rc 1 | rc 1 | absent de la liste | - | non | non | ambiguë : contenu de l'ensemble non donné | test faux (reproduit à tort : échec sur le dépôt d'origine) |
| boltons-014 | OrderedMultiDict.addlist (return_anticipe) | non | rc 0 | rc 0 | absent de la liste | - | non | non | claire et observable : len(OrderedMultiDict([])) = 1 au lieu de 0 | non reproduit : le test ne détecte pas la mutation |
| boltons-015 | ThresholdCounter.__getitem__ (constante) | non | rc 2 | rc 2 | absent de la liste | - | non | non | ambiguë : contenu du compteur non donné | test faux (non reproduit, test en échec ou erreur sur le dépôt d'origine) |

Lecture de la colonne « issue (d) » : claire 1 (014) ; ambiguë 7 (003, 004, 006, 007, 008, 013, 015) ;
incohérente ou hors API publique 7 (001, 002, 005, 009, 010, 011, 012).

Légende : « rc » = code de sortie pytest (0 = le test passe, 1 = échec d'assertion ou d'exécution,
2 = erreur de collecte). Les rangs « absent de la liste » sont dans `child.json` : la fonction n'apparaît pas
parmi les candidats retenus.

## Totaux par première cause

| Cause (première dans la chaîne) | Cas | Nombre |
|---|---|---|
| Non reproduit : le test ne détecte pas la mutation | 002, 009, 011, 014 | 4 |
| Test faux : reproduit à tort (échec sur l'origine), ou non reproduit parce que le test est en échec ou en erreur sur l'origine | 001, 003, 004, 006, 007, 013 (reproduits à tort) ; 005, 008, 010, 015 (non reproduits) | 10 |
| Localisation ratée | 012 | 1 |
| Patch au bon endroit mais faux | aucun | 0 |
| Autre | aucun | 0 |
| **Total** | | **15** |

## Faits notables

- **Le test de reproduction est le goulot.** Sur 15 cas, 10 ont un test faux, 4 un test qui ne détecte pas la
  mutation, 1 cas atteint la localisation (012). Aucun cas n'atteint l'évaluation de la qualité du patch.
- **boltons-001 : l'issue décrit un comportement que le dépôt d'origine n'a pas.** `LRI(values={})` renvoie 0
  aussi sur le code d'origine ; le test « len == 2 » échoue donc sur l'origine. La mutation (`is not` → `is`)
  agit sur un autre chemin que celui décrit par l'issue.
- **boltons-004 : c'est le seul cas où un édit inverse touche la fonction mutée**, mais le test de
  reproduction échoue aussi sur le dépôt d'origine : le patch serait jugé contre un mauvais oracle.
- **Patchs hors de la fonction mutée** : pour 001, les patchs modifient `LRI.__init__` et non `LRI.update`
  (la fonction mutée). Pour 007, la fonction mutée est `Stats.__init__` : un édit sur deux la touche, les autres
  touchent `_calc_rel_std_dev`.
- **Sorties LLM** : 67 lignes au total, dont un seul échec de format (un appel `explain` renvoyant un JSON
  tronqué, réessayé avec succès). Le problème n'est pas le format de sortie.

## Trois hypothèses de correction, par impact attendu (non implémentées)

1. **Valider le test de reproduction sur le dépôt d'origine avant de l'accepter, et renvoyer l'échec au LLM.**
   Un test qui échoue ou erre sur l'origine est refusé, et le LLM reçoit la sortie pytest. Cela couvre les 10
   tests faux, et oriente les 4 tests qui ne détectent pas la mutation (« passe aussi sur le code bogué »).
   Impact attendu : le plus élevé, potentiellement 14 cas sur 15. Coût : une exécution de test par tentative,
   dans les tentatives déjà bornées.
2. **Contraindre le test à utiliser l'API publique avec des valeurs attendues vérifiables.** Le prompt de
   `reproduce` demanderait que la valeur attendue soit justifiée par le code d'origine, ou que le test compare
   deux appels sans valeur littérale. Cela cible les issues ambiguës et incohérentes (14 cas). Limite : une partie
   du problème vient de la génération des issues du benchmark, hors agent.
3. **Élargir la localisation quand la fonction est absente de la liste (012 et les cas sans test valide).**
   Ajouter les symboles appelés par le test de reproduction et leurs voisins, au lieu de s'appuyer seulement sur
   la trace. Impact attendu faible (1 cas), mais il conditionne l'évaluation des patchs une fois les tests réparés.

Ces hypothèses ne sont pas implémentées. Pour les tester, il faudra un jeu où les issues ambiguës ou
incohérentes (001, 002, 005, 007, 009, 010, 011, 012) sont corrigées. Cela relève d'une autre décision, synth60
étant figé.
