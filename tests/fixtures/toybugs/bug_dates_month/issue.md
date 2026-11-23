Titre : Le cycle de facturation plante pour les abonnements du 31

Bonjour,

Un abonnement souscrit le 31 janvier plante au calcul du cycle suivant :

    ValueError: day is out of range for month

L'appel est next_cycle(date(2024, 1, 31)). Le cycle suivant devrait démarrer le dernier
jour de février (2024 est bissextile), pas provoquer une erreur. Les abonnements du 15
fonctionnent normalement.

Attendu : next_cycle(date(2024, 1, 31)) == date(2024, 2, 29).

Merci.
