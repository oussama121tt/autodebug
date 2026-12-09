Titre : Remise de 10 % au lieu des 20 % annoncés

Bonjour,

La campagne affiche « -20 % sur tout le catalogue », mais la facture ne déduit que
10 %. Pour un article à 200 €, invoice_line("Lampe", 200) affiche 20,00 € de remise
au lieu des 40,00 € attendus.

Attendu : invoice_line("Lampe", 200) == "Lampe : 160.00 €".

Merci.
