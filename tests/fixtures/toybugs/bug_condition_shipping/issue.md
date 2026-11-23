Titre : Livraison payante pour une commande de 50 € pile

Bonjour,

La bannière annonce « livraison offerte dès 50 € ». Pourtant, avec un panier de 50 €
pile, total_with_shipping(50.0) renvoie 54.90 : les frais de port sont encore facturés.
À 50,01 €, la livraison est bien offerte.

Attendu : total_with_shipping(50.0) == 50.0.

Merci.
