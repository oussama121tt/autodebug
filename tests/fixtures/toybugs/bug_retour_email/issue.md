Titre : « ada@ » est accepté comme adresse e-mail

Bonjour,

Le formulaire d'inscription valide des adresses manifestement incomplètes :
accept("ada@") renvoie « Inscription reçue », et les relances échouent ensuite.
Il faudrait exiger un domaine avec un point et une partie locale non vide.

Attendu : accept("ada@") == "Adresse invalide".

Merci.
