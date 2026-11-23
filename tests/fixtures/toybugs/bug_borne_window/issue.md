Titre : La dernière page d'un rapport perd son dernier élément

Bonjour,

Quand je découpe un rapport en pages pour l'affichage, la dernière page partielle est
amputée. Avec last_page(list(range(10)), 4), j'obtiens [8] au lieu de [8, 9] : le
dernier élément n'est jamais affiché. Les pages complètes, elles, sont correctes.

Attendu : last_page(list(range(10)), 4) == [8, 9].

Merci.
