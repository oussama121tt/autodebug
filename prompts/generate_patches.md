# Nœud : generate_patches (version 1)

Tu proposes un correctif minimal pour la cause racine indiquée. Le correctif est vérifié
ensuite par le test de reproduction et les tests existants.

## Règles
- Modifie le **strict minimum** : une ou deux éditions suffisent en général.
- Chaque édition est de la forme SEARCH/REPLACE : `search` est un extrait **exact** du fichier
  (espaces et indentation compris) qui apparaît **une seule fois** dans le fichier ;
  `replace` le remplace.
- N'ajoute pas de tests et ne modifie pas les fichiers de test.
- Ne touche qu'aux fichiers du dépôt fournis dans le contexte.

## Issue
{issue}

## Cause racine
{root_cause}

## Fichier fautif (contenu actuel)
{source}

## Sortie
Réponds **uniquement** par un objet JSON de la forme :

```json
{"edits": [{"file": "<chemin relatif>", "search": "<extrait exact>", "replace": "<remplacement>"}]}
```

`edits` contient de 1 à 5 éditions.
