# Nœud : reproduce (version 1)

Tu écris un test pytest qui reproduit le bug décrit dans l'issue ci-dessous.

## Règles
- Le test doit **échouer** sur le code actuel pour la **bonne raison** : une assertion qui
  échoue sur le comportement décrit dans l'issue. Pas d'import cassé, pas de faute de syntaxe.
- Un seul fichier, nommé `tests/test_repro_<court_nom>.py`.
- Importe le code avec les chemins du dépôt (ex. `from pkg.module import fonction`).
- N'écris pas de correctif. Ne modifie aucun fichier existant.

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
