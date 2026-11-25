# Choix de la configuration F3 (règle du 25/11/2026 et son complément 16k / 32k)

> ENSEMBLE DE DÉVELOPPEMENT (dev_easy) : choix de réglage.

## Toutes les tâches valides communes

- Tâches valides dans les deux passes : **25**.
- Résolu strict : `secours,fenetres` = 1 ; `secours,fenetres,repro` = 1.
- Reproductions : `secours,fenetres` = 13 ; `secours,fenetres,repro` = 14.
- McNemar (rapporté, ne décide pas) : {'A_seul': 0, 'B_seul': 0, 'p_exact': 1.0, 'decide': False}.
- Désigne : `secours,fenetres,repro` (critère 2 : reproductions réussies (égalité sur les tâches résolues)).

## Sensibilité : tâches en 32k dans les deux passes

- Tâches valides dans les deux passes : **12**.
- Résolu strict : `secours,fenetres` = 0 ; `secours,fenetres,repro` = 0.
- Reproductions : `secours,fenetres` = 7 ; `secours,fenetres,repro` = 7.
- McNemar (rapporté, ne décide pas) : {'A_seul': 0, 'B_seul': 0, 'p_exact': 1.0, 'decide': False}.
- Désigne : `secours,fenetres` (égalité complète : la configuration la plus simple (secours,fenetres)).

**Configuration choisie : `secours,fenetres`** (analyses divergentes (toutes tâches / 32k seul) : secours,fenetres ; analyses divergentes).
