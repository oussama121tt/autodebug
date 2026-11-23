Titre : L'export des inscrits échoue sur les prénoms accentués

Bonjour,

Dès qu'un inscrit s'appelle « Zoé », l'export de la liste plante :

    UnicodeEncodeError: 'ascii' codec can't encode character '\xe9'

L'appel est export_names(path, ["Zoé", "Ana"]). Le fichier produit doit rester en
UTF-8, comme le reste de nos exports.

Attendu : le fichier contient « Zoé » et « Ana », relisible en UTF-8.

Merci.
