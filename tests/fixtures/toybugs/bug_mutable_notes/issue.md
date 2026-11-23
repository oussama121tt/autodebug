Titre : Les notes d'une analyse apparaissent dans la suivante

Bonjour,

Dans l'interface, chaque nouvelle analyse devrait partir d'un carnet vide. Or la
deuxième analyse affiche encore les notes de la première : add_to_digest("y") renvoie
["x", "y"] après un premier appel add_to_digest("x"). Les carnets ne sont pas
indépendants.

Attendu : un appel isolé renvoie ["y"].

Merci.
