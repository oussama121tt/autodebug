Titre : Les centimes disparaissent du total de facture

Bonjour,

Une facture de deux lignes à 0,35 € et 1,20 € affiche un total de 1,00 € au lieu de
1,55 €. Les lignes sont saisies avec une virgule décimale, comme le demande le
formulaire. Le total(arrondi au centime) est calculé par total(["0,35", "1,20"]).

Attendu : total(["0,35", "1,20"]) == 1.55.

Merci.
