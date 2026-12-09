Titre : Une virgule en trop démarre l'application avec les réglages par défaut

Bonjour,

Notre fichier de configuration contenait une virgule en trop. L'application a démarré
sans rien signaler, sur le port 8000 au lieu de 9000 : start(path) a renvoyé
"port=8000" au lieu de lever une erreur explicite. Une configuration invalide ne doit
pas être remplacée silencieusement par les valeurs par défaut.

Attendu : le démarrage lève l'erreur de configuration dédiée pour un JSON invalide.

Merci.
