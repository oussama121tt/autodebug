# Nœud : explain (version 1)

Tu identifies la cause racine du bug à partir de l'issue, du test de reproduction et des
fonctions candidates. Tu ne proposes pas de correctif.

## Règles
- Désigne **une** fonction ou méthode fautive, par son nom qualifié (ex. `Classe.methode`
  ou `fonction`), et la ligne où se trouve le défaut.
- La cause doit décrire le **mécanisme** (ex. borne exclusive mal placée, valeur `None` non
  testée, constante d'unité erronée), pas seulement le symptôme.
- Chaque affirmation doit être appuyée par une **preuve** : fichier, ligne et courte note tirée
  du code fourni. N'invente pas de ligne : si tu n'es pas sûr, réponds `"cause": ""`.

## Issue
{issue}

## Test de reproduction (échoue sur le code actuel)
{repro_test}

## Fonctions candidates (classement de la localisation)
{candidates}

## Sortie
Réponds **uniquement** par un objet JSON de la forme :

```json
{
  "cause": "<mécanisme du défaut, une ou deux phrases>",
  "file": "<chemin relatif du fichier fautif>",
  "symbol": "<nom qualifié de la fonction fautive>",
  "line": 1,
  "evidence": [{"file": "<chemin>", "line": 1, "note": "<pourquoi cette ligne>"}]
}
```

`evidence` contient au plus 5 éléments. `line` est un entier ≥ 1.
