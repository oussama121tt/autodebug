Titre : Fiche profil en erreur quand le nom est vide

Bonjour,

Notre formulaire accepte un nom composé uniquement d'espaces (champ obligatoire mais
non nettoyé). Depuis, la fiche profil plante :

    IndexError: string index out of range

L'appel fautif est avatar_alt({"name": "   "}) ; l'avatar devrait simplement afficher
un texte de repli.

Attendu : avatar_alt({"name": "   "}) == "Avatar de ?".

Merci.
