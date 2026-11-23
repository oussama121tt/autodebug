Titre : Le panier plante dès qu'on saisit une quantité

Bonjour,

Quand un client saisit 3 articles à 2,50 €, le récapitulatif plante :

    TypeError: can't multiply sequence by non-int of type 'float'

L'appel est line_total("3", 2.50). La quantité devrait être un nombre, pas le texte
saisi tel quel.

Attendu : line_total("3", 2.50) == 7.5.

Merci.
