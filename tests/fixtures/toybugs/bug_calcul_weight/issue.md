Titre : Les étiquettes annoncent 22 kg pour un colis de 10 lb

Bonjour,

Notre transporteur facture au kilogramme. Pour un colis de 10 livres, l'étiquette
générée par label_weight(10) affiche « 22.05 kg », soit plus du double du poids réel
(environ 4,5 kg). Les petits colis sont donc surfacturés.

Attendu : label_weight(10) == "4.54 kg".

Merci.
