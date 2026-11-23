Titre : L'export des utilisateurs n'est pas relisible

Bonjour,

Le fichier produit par export_users(path, ["Ada", "Bob"]) ne s'ouvre pas dans notre
outil d'import : celui-ci attend un objet JSON et reçoit une simple chaîne de texte.
Un lecteur JSON renvoie :

    TypeError: string indices must be integers

Le fichier doit rester du JSON valide, avec le nombre d'utilisateurs exportés.

Attendu : json.loads(contenu)["count"] == 2.

Merci.
