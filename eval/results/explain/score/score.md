# Scoring du kit d'évaluation des explications

Date : 2026-12-09T11:05:15+00:00. Tâches : 21, annotations : 21, annotateurs : juge_llm.

Les différences du test de Wilcoxon sont `A1 - référence`. Une valeur positive favorise A1.

## Notes agrégées (moyenne des annotateurs par tâche)

| Source | Critère | n | Moyenne | IC 95 % |
|---|---|---:|---:|---|
| A1 | Cause correcte | 21 | 2.8095 | [2.1417 ; 3.5238] |
| A1 | Emplacement correct | 21 | 2.8571 | [2.1429 ; 3.5250] |
| A1 | Preuves vérifiables | 21 | 2.1429 | [1.6190 ; 2.7143] |
| A1 | Clarté | 21 | 2.9048 | [2.3810 ; 3.3810] |
| reference | Cause correcte | 21 | 2.8571 | [2.1905 ; 3.5714] |
| reference | Emplacement correct | 21 | 2.8571 | [2.1429 ; 3.5250] |
| reference | Preuves vérifiables | 21 | 2.0476 | [1.5714 ; 2.5714] |
| reference | Clarté | 21 | 2.9048 | [2.3810 ; 3.4286] |

## Test de Wilcoxon apparié (agrégé)

| Critère | n | W+ | z | p | Méthode |
|---|---:|---:|---:|---:|---|
| Cause correcte | 3 | 2.5 | non mesuré | 1 | exact (énumération des signes) |
| Emplacement correct | 0 | non mesuré | non mesuré | non mesuré | non mesuré |
| Preuves vérifiables | 4 | 7 | non mesuré | 0.5 | exact (énumération des signes) |
| Clarté | 3 | 3 | non mesuré | 1 | exact (énumération des signes) |

## Accord inter-annotateurs (kappa pondéré, poids quadratiques)

| Critère | Paires | Kappa moyen |
|---|---:|---:|
| Cause correcte | 0 | non mesuré |
| Emplacement correct | 0 | non mesuré |
| Preuves vérifiables | 0 | non mesuré |
| Clarté | 0 | non mesuré |

## Accord annotateur / juge LLM

Non mesuré : aucune note de juge LLM fournie.

## Préférence globale désanonymisée

| Source préférée | Nombre |
|---|---:|
| A1 | 4 |
| reference | 4 |
| egalite | 13 |

## Limites

- Les notes sont celles des CSV fournis ; score.py ne génère aucune annotation.
- Les IC 95 % sont des bootstrap percentiles (graine 42, 2000 rééchantillonnages).
- Wilcoxon porte sur A1 moins référence, après désanonymisation ; un p élevé n'établit pas une égalité.
- L'accord juge est non mesuré tant que le CSV/JSONL du juge LLM n'est pas fourni.
- Les comparaisons par critère ne sont pas corrigées pour la multiplicité : elles sont descriptives.
