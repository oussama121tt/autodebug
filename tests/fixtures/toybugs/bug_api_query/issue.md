Titre : Les liens avec un paramètre de suivi sont cassés

Bonjour,

Nos liens de campagne arrivent avec un paramètre « ?ref=mail ». En construisant le lien
vers la fiche, detail_url("https://x.test/page/3?ref=mail") produit une URL avec deux
points d'interrogation : « ... ?ref=mail?tab=info ». Le serveur ignore alors le second
paramètre.

Attendu : "https://x.test/page/3?ref=mail&tab=info".

Merci.
