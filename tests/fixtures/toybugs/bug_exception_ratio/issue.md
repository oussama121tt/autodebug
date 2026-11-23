Titre : Le tableau de bord plante quand aucun essai n'a été fait

Bonjour,

Le lendemain de la mise en service, avant le premier essai de la journée, la carte
« taux de succès » plante :

    ZeroDivisionError: division by zero

L'appel est success_rate(0, 0). Un projet sans essai devrait afficher 0 %, pas une
page d'erreur.

Attendu : success_rate(0, 0) == 0.

Merci.
