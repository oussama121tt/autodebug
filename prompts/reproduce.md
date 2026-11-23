# Nœud : reproduce (version 3)

Tu écris un test pytest qui reproduit le bug décrit dans l'issue ci-dessous.

## Règles
- Écris **un seul** test (une seule fonction `test_...`), court : **au plus 15 lignes de code**.
  Pas de variantes, pas de liste de cas, pas de docstring longue. La réponse doit tenir en peu de tokens.
- Le test doit **échouer** sur le code actuel pour la **bonne raison** : une assertion qui
  échoue sur le comportement décrit dans l'issue. Pas d'import cassé, pas de faute de syntaxe.
- **Utilise uniquement l'API publique** : n'importe et n'accède jamais à un nom privé (préfixe `_`).
- Un seul fichier, nommé `tests/test_repro_<court_nom>.py`.
- Importe le code avec les chemins du dépôt (ex. `from pkg.module import fonction`). Si une section
  « Chemin d'import réel » est donnée plus bas, recopie ces imports tels quels.
- Si un test existant du module est donné plus bas, imite sa façon d'importer et de préparer les données.
- N'écris pas de correctif. Ne modifie aucun fichier existant.

## Retour de l'essai précédent
{feedback}

## Issue
{issue}

## Fichiers du dépôt (extraits pertinents)
{context}

## Sortie
Réponds **uniquement** par un objet JSON de la forme :

```json
{"file": "tests/test_repro_<nom>.py", "code": "<contenu complet du fichier pytest>"}
```

Champs : `file` (chaîne, chemin relatif), `code` (chaîne, contenu complet du fichier).
