# Nœud : judge_repro (version 1)

Tu juges un test de reproduction. Le test a échoué sur le code actuel. Dis si l'échec est
**cohérent avec l'issue**, c'est-à-dire si le message d'échec correspond au bogue décrit,
et non à une autre cause (erreur de l'appel, valeur attendue inventée, comportement voulu).

## Issue
{issue}

## Test
{test}

## Sortie pytest (fin)
{sortie}

## Sortie
Réponds **uniquement** par un objet JSON :

```json
{"coherent": true, "raison": "<justification courte>"}
```

`coherent` est `true` seulement si l'échec correspond clairement au bogue de l'issue.
