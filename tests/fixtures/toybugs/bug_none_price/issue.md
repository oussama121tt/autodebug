Titre : Import de catalogue en échec sur les articles sans prix

Bonjour,

Certains articles importés n'ont pas encore de prix (le champ est absent du JSON).
L'affichage de leur fiche plante avec :

    KeyError: 'price'

Un article sans prix devrait s'afficher à 0,00 € plutôt que faire tomber la page.

Attendu : price_label({"name": "Lampe"}) == "0.00 €".

Merci.
