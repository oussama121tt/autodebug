# Critères de réussite — dépôts jouets K5

Écrits **avant** tout run du pipeline, pour ne pas juger après coup.

Structure de chaque cas : `<cas>/repo/` (code bogué + tests existants qui passent), `<cas>/issue.txt`
(texte de l'issue, seule entrée de l'agent), `<cas>/oracle/reference.patch` (patch de référence,
**caché** : jamais lu par le pipeline, seulement par le harnais d'évaluation).

## Oracle de reproduction (par cas)

Un test de reproduction est **OK** si et seulement si :
1. il s'exécute (pas d'erreur de syntaxe, d'import ou de collecte) ;
2. il **échoue** sur le code bogué, avec une **AssertionError** (ou une exception attendue par
   l'assertion), et non sur un ImportError/SyntaxError/NameError ;
3. il **passe** après application de `oracle/reference.patch` (vérifié avec `git apply`) ;
4. les tests existants de `repo/` passent avant et après le patch de référence.

## Rang de la bonne fonction

« Bonne fonction » = le symbole qui contient le défaut, défini d'avance :

| Cas | Bonne fonction | Fichier |
|---|---|---|
| bug_pagination | `paginate` | `pkg/pagination.py` |
| bug_none_name | `normalize_name` | `pkg/users.py` |
| bug_units_kib | `to_bytes` (et la constante `KIB`) | `pkg/sizes.py` |

Rang = position (1 = premier) de cette fonction dans la liste de candidats renvoyée par
`localize`. Une fonction absente de la liste = « non classée ».

## Explication jugée correcte

L'explication (RootCause : cause, fichier, symbole, ligne, preuves) est **correcte** si elle :
- désigne le **symbole** de la bonne fonction (champ `symbol`) ET le **bon fichier** ;
- mentionne **au moins un mot-clé de chaque liste** ci-dessous (dans `cause` ou `evidence`) :

| Cas | Liste A (le mécanisme) | Liste B (l'élément précis) |
|---|---|---|
| bug_pagination | « décalage », « off-by-one », « borne », « fin », « exclusif », « -1 » | « end », « slice », « tranche », « page_size », « items[ » |
| bug_none_name | « None », « absent », « manquant », « get » | « name », « strip », « .get(" » |
| bug_units_kib | « 1000 », « 1024 », « kibi », « unité », « conversion » | « KIB », « octets », « bytes », « 1024 » |

Une explication qui décrit un symptôme (« ça plante », « résultat faux ») sans mécanisme **n'est
pas** correcte. Le jugement est fait par rapport au patch de référence, pas au ressenti.

## Mesures à rapporter (sans inventer)

Par cas : reproduction OK oui/non ; rang de la bonne fonction ; explication correcte oui/non ;
durée réelle de chaque étape (index, reproduce, localize, explain, report) ; nombre d'appels LLM
et de jetons. Ce qui n'est pas mesuré s'écrit « non mesuré ».
