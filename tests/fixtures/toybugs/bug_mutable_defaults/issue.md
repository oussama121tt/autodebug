Titre : Le thème sombre reste appliqué après la déconnexion

Bonjour,

Un utilisateur choisit le thème sombre (theme_name({"theme": "dark"})). Après sa
déconnexion, la page de connexion reste sombre, et theme_name({}) renvoie « dark »
pour tous les utilisateurs suivants. Le choix individuel contamine les réglages
globaux.

Attendu : après un choix « dark », theme_name({}) == "light".

Merci.
