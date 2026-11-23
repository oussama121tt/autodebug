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

## Version 2 — modifications du 19 novembre 2026 (L0, avant tout run de K5b / L3)

La v1 ci-dessus est conservée telle quelle. Raisons de la v2 : la v1 rejetait une reproduction
valable (exception levée dans le code bogué, sans mot « AssertionError ») et acceptait les
sous-chaînes de mots trop courts (« fin » dans « définie »).

**Reproduction v2.** Le test est **valide** si l'échec se produit :
- soit sur une **assertion** (AssertionError, ou `assert x == y` réécrit par pytest) ;
- soit par une **exception levée dans du code non-test** (dernière trame du traceback hors `tests/`,
  `test_*.py`, `*_test.py`, `conftest.py`).
Il est **invalide** si l'erreur vient du test lui-même : ImportError, ModuleNotFoundError,
SyntaxError, NameError, erreur de fixture, erreur de collecte, ou exception dont la dernière trame
est dans le test.

**Juge des explications v2.** Mots-clés recherchés **en mots entiers** (`\b`), insensibles à la
casse, **d'au moins 4 caractères**. Les mots plus courts sont retirés des listes.

| Cas | Mécanisme (≥ 1) | Élément (≥ 1) |
|---|---|---|
| bug_pagination | décalage, off-by-one, borne, exclusif | slice, tranche, page_size, items |
| bug_none_name | None, absent, manquant | name, strip |
| bug_units_kib | 1000, 1024, kibi, unité, conversion | octets, bytes, 1024, kibi |

Le symbole et le fichier attendus restent exigés, comme en v1.

## Mesures à rapporter (sans inventer)

Par cas : reproduction OK oui/non ; rang de la bonne fonction ; explication correcte oui/non ;
durée réelle de chaque étape (index, reproduce, localize, explain, report) ; nombre d'appels LLM
et de jetons. Ce qui n'est pas mesuré s'écrit « non mesuré ».

## Version 3 — modifications du 23 novembre 2026 (F2, avant tout run)

La v1 et la v2 ci-dessus sont conservées telles quelles ; la v3 étend le corpus et fixe les
critères de vérification des nouveaux jouets. Elle est écrite **avant** tout essai du pipeline
sur les 24 nouveaux cas.

**Corpus.** 27 jouets au total : les 3 historiques (`bug_pagination`, `bug_none_name`,
`bug_units_kib`) et 24 nouveaux, soit 2 par famille (un **simple**, un **difficile**), sur les
12 familles : borne ; None ou vide ; condition ; constante ou calcul ; exception inattendue ;
mauvaise valeur de retour ; API mal utilisée ; types et conversions ; état mutable ; gestion
d'erreur ; texte/encodage/regex ; flottants ou dates.

- **Simple** : le défaut tient sur une ligne, dans une seule fonction.
- **Difficile** : la cause est dans une autre fonction ou un autre fichier que le symptôme.

**Format (contrat avec l'agent).** Pour chaque nouveau jouet, `tests/fixtures/toybugs/<nom>/` :

| Élément | Rôle | Visible par l'agent |
|---|---|---|
| `repo/` | paquet Python réaliste (2 à 5 fichiers) + tests existants qui passent sur le code bogué | oui |
| `issue.md` | rapport de bug utilisateur (symptôme, appel, obtenu, attendu) | oui (seule entrée avec `repo/`) |
| `oracle/patch.diff` | correction de référence | **non** |
| `oracle/test_hidden.py` | test qui échoue sur le code bogué et passe après le patch | **non** |
| `meta.json` | `famille`, `difficulte`, `titre` | métadonnées d'évaluation |

Les trois jouets historiques gardent `issue.txt` et `oracle/reference.patch` (non modifiés) ;
seuls `oracle/test_hidden.py` et `meta.json` leur sont ajoutés.

**Anti-fuite (v3).** Dans `issue.md`, aucun nom de fonction modifiée par le patch et aucun nom
de fichier modifié ne doit apparaître (comparaison en mots entiers, insensible à la casse).
L'issue peut nommer la fonction publique appelée quand celle-ci n'est pas corrigée. Les
`issue.txt` historiques ne sont pas soumis à ce contrôle (consigne : ne pas les modifier).

**Vérification exécutable — `scripts/verify_toybugs.py`.** Un jouet est **conforme** si les
six contrôles passent :

1. les tests existants de `repo/tests` sont verts sur le code bogué ;
2. `oracle/test_hidden.py` est **rouge** sur le code bogué, par une **AssertionError** ou une
   exception levée dans le code non-test (pas d'ImportError, ModuleNotFoundError, SyntaxError,
   NameError, ni erreur de collecte) ;
3. `oracle/patch.diff` s'applique proprement (`git apply --check` puis `git apply`) ;
4. le test caché est **vert** après le patch ;
5. la suite complète `repo/tests` (tests existants + test caché) est **verte** après le patch ;
6. l'issue respecte l'anti-fuite v3.

Le script tourne chaque jouet dans une copie temporaire : il ne modifie ni `repo/` ni les
fichiers suivis. Critère d'acceptation de l'étape D1 : **27/27**.

**Mesures K5 à rapporter (inchangées, v2).** Par cas : reproduction OK oui/non, rang de la
bonne fonction, explication correcte oui/non, durée par étape, appels et jetons LLM. La « bonne
fonction » de chaque nouveau jouet est celle qui contient la ligne modifiée par
`oracle/patch.diff` (elle est déduite du patch par le script ; elle n'est pas écrite dans
l'issue). Ce qui n'est pas mesuré s'écrit « non mesuré ».

**Limites connues.** Les jouets ne mesurent que la mécanique du pipeline, pas la qualité sur de
vrais dépôts ; les 24 nouveaux cas sont écrits à la main et n'ont pas été validés par un run
LLM au moment de leur ajout (« non mesuré »).
