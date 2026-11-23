Titre : L'aperçu des titres dépasse la largeur prévue

Bonjour,

Dans le fil, j'affiche un aperçu avec preview(titre, 5). Pour le titre « abcdefghij »,
j'obtiens « abcdef… » : six caractères avant les points de suspension, alors que la
colonne n'en prévoit que cinq. La ligne déborde donc de la carte.

Attendu : preview("abcdefghij", 5) == "abcde…".

Merci.
