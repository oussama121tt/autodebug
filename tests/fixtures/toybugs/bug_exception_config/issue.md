Titre : La commande show plante sur une configuration minimale

Bonjour,

Notre fichier de configuration ne contient que le bloc « storage » ; le bloc
« network » est facultatif et absent. La commande show plante alors avec :

    KeyError: 'network'

Elle devrait appliquer la valeur par défaut (30) au lieu de planter.

Attendu : show({"sections": {}}) == "timeout=30".

Merci.
