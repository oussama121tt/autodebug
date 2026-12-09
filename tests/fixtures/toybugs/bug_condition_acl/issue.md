Titre : Un document verrouillé reste modifiable par son propriétaire

Bonjour,

Nous avons ajouté un verrou sur les documents en cours de relecture. Problème : un
propriétaire voit toujours le bouton « Modifier » sur un document verrouillé, alors
qu'un simple lecteur ne le voit plus. Le verrou ne protège donc pas les documents des
personnes qui les possèdent, qui sont justement celles à qui il s'adresse.

Attendu : edit_url({"role": "owner"}, {"id": 3, "locked": True}) is None, et le bouton
reste présent sur un document non verrouillé.

Merci.
