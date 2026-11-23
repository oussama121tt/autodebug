Titre : Le collecteur nocturne s'arrête sur un dépassement de délai

Bonjour,

Quand le serveur distant met trop de temps à répondre, le collecteur de nuit s'arrête
avec :

    TimeoutError: timed out

Une panne réseau passagère devrait être traitée comme une indisponibilité (flux vide),
pas comme une erreur fatale. Le cas « connexion refusée » est déjà bien géré.

Attendu : fetch_feed(transport_en_timeout) == "".

Merci.
