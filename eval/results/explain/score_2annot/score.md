# Scoring du kit d'évaluation des explications

Date : 2026-12-09T11:19:08+00:00. Tâches : 21, annotations : 42, annotateurs : claude_annotateur2, juge_llm.

Les différences du test de Wilcoxon sont `A1 - référence`. Une valeur positive favorise A1.

## Notes agrégées (moyenne des annotateurs par tâche)

| Source | Critère | n | Moyenne | IC 95 % |
|---|---|---:|---:|---|
| A1 | Cause correcte | 21 | 2.881 | [2.3810 ; 3.3815] |
| A1 | Emplacement correct | 21 | 2.7857 | [2.2381 ; 3.3810] |
| A1 | Preuves vérifiables | 21 | 2.3095 | [1.9286 ; 2.7381] |
| A1 | Clarté | 21 | 3.1667 | [2.8333 ; 3.5000] |
| reference | Cause correcte | 21 | 2.8095 | [2.3333 ; 3.2857] |
| reference | Emplacement correct | 21 | 2.8333 | [2.2857 ; 3.4048] |
| reference | Preuves vérifiables | 21 | 2.1905 | [1.8810 ; 2.5238] |
| reference | Clarté | 21 | 3.0952 | [2.7857 ; 3.4048] |

## Test de Wilcoxon apparié (agrégé)

| Critère | n | W+ | z | p | Méthode |
|---|---:|---:|---:|---:|---|
| Cause correcte | 6 | 11.5 | non mesuré | 0.9062 | exact (énumération des signes) |
| Emplacement correct | 1 | 0 | non mesuré | 1 | exact (énumération des signes) |
| Preuves vérifiables | 9 | 31 | non mesuré | 0.3633 | exact (énumération des signes) |
| Clarté | 11 | 33 | non mesuré | 1 | exact (énumération des signes) |

## Accord inter-annotateurs (kappa pondéré, poids quadratiques)

| Critère | Paires | Kappa moyen |
|---|---:|---:|
| Cause correcte | 1 | 0.3074 |
| Emplacement correct | 1 | 0.5998 |
| Preuves vérifiables | 1 | 0.1908 |
| Clarté | 1 | 0.2038 |

## Accord annotateur / juge LLM

Non mesuré : aucune note de juge LLM fournie.

## Préférence globale désanonymisée

| Source préférée | Nombre |
|---|---:|
| A1 | 8 |
| reference | 8 |
| egalite | 26 |

## Limites

- Les notes sont celles des CSV fournis ; score.py ne génère aucune annotation.
- Les IC 95 % sont des bootstrap percentiles (graine 42, 2000 rééchantillonnages).
- Wilcoxon porte sur A1 moins référence, après désanonymisation ; un p élevé n'établit pas une égalité.
- L'accord juge est non mesuré tant que le CSV/JSONL du juge LLM n'est pas fourni.
- Les comparaisons par critère ne sont pas corrigées pour la multiplicité : elles sont descriptives.
