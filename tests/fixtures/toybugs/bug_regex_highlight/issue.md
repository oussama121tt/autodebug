Titre : Un terme de recherche comme « C++ » fait planter les résultats

Bonjour,

La recherche de « C++ » renvoie une page d'erreur :

    re.error: multiple repeat at position 1

L'appel est snippet("C++ et C", "C++"). Les termes contenant des caractères
spéciaux (+, ., [, parenthèses) sont interprétés comme une expression régulière.
La recherche doit traiter le terme comme du texte littéral.

Attendu : snippet("C++ et C", "C++") == "<mark>C++</mark> et C".

Merci.
