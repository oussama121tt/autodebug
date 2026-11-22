# Interface graphique d'autodebug

Branche `ui`. Interface web **100 % locale et hors ligne** : FastAPI + Jinja2 côté serveur, HTMX pour
l'interactivité, CSS écrit à la main, polices et scripts embarqués dans `src/autodebug/ui/static/`.

## Lancer

```powershell
python -m uv run autodebug ui            # http://127.0.0.1:8765
python -m uv run autodebug ui --port 8770
python -m uv run autodebug ui --dev       # mode développement : guide de style (/guide) visible
```

- L'interface n'écoute **que sur 127.0.0.1**. Toute autre adresse (`0.0.0.0`, `::`, `localhost`, IP du
  réseau) est refusée avant le démarrage (`autodebug/ui/server.py::check_host`, code de sortie 2).
- En plus, chaque requête dont l'en-tête `Host` n'est pas local reçoit 403 (protection contre le DNS
  rebinding), et toute requête modifiante (`POST`) venant d'une autre origine aussi (CSRF). En-têtes :
  `Content-Security-Policy: default-src 'self'` (le navigateur refuserait de toute façon une ressource
  distante), `X-Content-Type-Options`, `Referrer-Policy`.

## État par phase

| Phase | Contenu | État |
|---|---|---|
| U1 | Charte (jetons CSS, deux thèmes, composants), squelette FastAPI, écran Système, guide de style | **fait** |
| U1b | Corrections de design après relecture des captures (voir « Corrections U1b ») | **fait** |
| U2 | Analyse en direct + rapport final (bugs jouets) | à faire (feu vert attendu) |
| U3 | Historique + relecture | à faire |
| U4 | Résultats d'évaluation | à faire |
| U5 | Nouvelle analyse sur tâche de tuning (Podman), finitions, accessibilité | à faire |

## Écrans (U1)

| Écran | Route | Rôle |
|---|---|---|
| Système | `/systeme` | llama-server (état, modèle, contexte, vitesse), GPU (VRAM, utilisation, température, pilote), machine Podman, espace disque ; démarrer / arrêter llama-server. Actualisation toutes les 15 s |
| Guide de style | `/guide` | **Mode `--dev` seulement** (404 sinon, absent du menu) : tous les composants, et le tableau des contrastes WCAG calculé en direct |
| Autres | `/`, `/analyse`, `/historique`, `/resultats` | Grisés dans le menu avec un badge « bientôt » ; page « Bientôt disponible » |

Sondes de l'écran Système (`autodebug/ui/system.py`), toutes avec un délai court, lancées en parallèle :

- **llama-server** : `GET /health` puis `/props` (nom du modèle, contexte).
  **Vitesse réelle** : quand le serveur expose `/metrics` (lancé par l'interface, qui ajoute `--metrics`),
  débit moyen depuis son démarrage = `tokens_predicted_total / tokens_predicted_seconds_total` (génération)
  et `prompt_tokens_total / prompt_seconds_total` (lecture). Les jauges `*_tokens_seconds` de llama-server
  ne sont **pas** utilisées : elles sont remises à zéro à chaque lecture de `/metrics`, donc fausses dès
  qu'un autre client les a lues (constaté pendant l'essai réel). **Repli**, affiché comme tel avec sa
  source et sa date : le dernier appel journalisé (champ `timings` des JSONL de `data/logs/`) quand
  `/metrics` est absent ou sans génération depuis le démarrage. Sans rien : « non mesuré ».
- **GPU** : `nvidia-smi --query-gpu=…`. **Podman** : `podman machine list --format json`.
  **Disque** : lecteur du dossier de données ; alerte sous 20 Go libres.
- **Démarrer** lance `scripts\llama-server.ps1 -Model 2b|9b -Metrics -DataDir <données>` détaché
  (journal `data/logs/llama-ui.log`) et enregistre le PID du lanceur dans `data/logs/llama-ui.json`.
  Refusé si un serveur répond déjà. Si le lanceur meurt dans les 3 s, l'échec est affiché avec la fin du
  journal (il passait auparavant pour un succès).
- **Arrêter** n'arrête **que** le processus qui écoute sur le port configuré (8080), identifié par son PID
  (`netstat -ano`), après vérification que c'est bien `llama-server.exe` (`tasklist`). Jamais
  `taskkill /IM` : aucun autre llama-server.exe n'est touché. Le bouton ouvre d'abord un panneau de
  confirmation qui donne le PID, son parent, et dit si le serveur a été lancé par l'interface (son parent
  est le lanceur enregistré) ou **non** (lancé à la main ou par E4 : avertissement explicite). Au moment
  de l'arrêt, le PID est revérifié : s'il a changé entre la confirmation et le clic, rien n'est arrêté.

## Captures

Générées par `python -m uv run --extra uishots python -m scripts.ui_screenshots` (Playwright, Edge ou
Chrome déjà installé : aucun Chromium téléchargé). Format 1366×768, pleine page, dans `docs/ui/`.

| Écran | Sombre | Clair |
|---|---|---|
| Système (9B lancé) | ![](ui/systeme-sombre.png) | ![](ui/systeme-clair.png) |
| Système, confirmation d'arrêt | ![](ui/systeme-arret-sombre.png) | ![](ui/systeme-arret-clair.png) |
| Système, serveur arrêté (boutons désactivés) | ![](ui/systeme-arrete-sombre.png) | ![](ui/systeme-arrete-clair.png) |
| Guide de style | ![](ui/guide-sombre.png) | ![](ui/guide-clair.png) |
| Écran en attente | ![](ui/en-attente-sombre.png) | ![](ui/en-attente-clair.png) |

Les valeurs de l'écran Système sont réelles : captures U1b du 22/11/2026 vers 12:45, 9B relancé par
l'interface pour l'occasion puis arrêté par elle (seul son PID). Le script lance deux instances, normale
et `--dev` (guide). Un sous-ensemble : `--ecrans systeme systeme-arret` (serveur lancé) ou
`--ecrans systeme-arrete` (serveur arrêté).

## Corrections U1b (après relecture des captures)

Toutes passent par les variables CSS et les composants (`templates/macros.html`), pas par des styles
au cas par cas.

1. **Menu** : plus d'étiquettes U2/U3/U4. Écran pas prêt = ligne grisée, non cliquable
   (`aria-disabled`), badge « bientôt » et texte caché « écran pas encore disponible ». Le guide de style
   n'apparaît qu'en mode `--dev`. Barre latérale élargie à 272 px pour que « Analyse en direct » et son
   badge tiennent sur une ligne.
2. **Cartes clé / valeur** : colonne des libellés commune, `--label-col: 152px` ; les valeurs s'alignent
   d'une carte à l'autre.
3. **Chemins** (composant `path`) : coupure seulement aux séparateurs (`<wbr>` après chaque `\` ou `/`,
   `word-break: keep-all`) ; au-delà de 36 caractères, raccourci au milieu (2 premiers et 2 derniers
   morceaux : `C:\Users\…\autodebug\data`), chemin complet au survol (`title`) et pour les lecteurs
   d'écran, bouton « copier » (presse-papiers, notification « Chemin copié »).
4. **Dates** : une seule fonction, `autodebug/ui/fmt.py::fr_datetime` (filtre `date`), format
   `22/11/2026 01:03`, heure locale (les dates ISO avec fuseau, comme celles de Podman, sont converties).
   Secondes seulement pour « Dernière lecture » (heure seule, date complète au survol).
5. **Jauges** (composant `meter`) : libellé « utilisé N % » ; accent sous 85 %, orange (`--warn`) avec
   icône d'alerte à partir de 85 % (`METER_WARN_AT`, constante unique dans `app.py`).
6. **Boutons d'état** : « Démarrer » désactivé si le serveur répond ou si un processus écoute déjà sur le
   port (chargement), « Arrêter » désactivé s'il n'y a rien. `aria-disabled` (pas `disabled`) pour que le
   bouton reste atteignable au clavier ; infobulle au survol et au focus, raison aussi en
   `aria-describedby`. Les boutons sont réactualisés avec les cartes (`hx-swap-oob`).
7. **Confirmation d'arrêt** : « Arrêter le PID … » en bouton plein danger (`--fail`, texte `--on-danger`),
   « Annuler » en bouton secondaire avec le focus initial ; `Échap` = Annuler ; après Annuler, le focus
   revient au bouton « Arrêter ».
8. **Carte « Piloter llama-server »** : une phrase visible, détails techniques dans un bloc « Détails »
   replié.
9. **En-tête** : « Dernière lecture : 12:45:28 » en petit à gauche d'« Actualiser », sur la même ligne,
   mis à jour à chaque actualisation ; sous-titre du logo « Débogage local » sur une ligne.

Deux ajustements de plus, vus sur les captures : « Modèle chargé » affiche « aucun (serveur arrêté) »
au lieu de « non mesuré » quand le serveur est arrêté (rien à mesurer), et la ligne « Contexte » est alors
masquée. Trois couples de contraste ajoutés (bouton danger plein, texte de jauge en alerte, infobulle) :
tous conformes AA dans les deux thèmes.

## Essai réel Démarrer → Arrêter (22/11/2026)

Fait par les routes de l'interface (`autodebug ui` sur 127.0.0.1:8765), port 8080 libre au départ.

1. **Démarrer (9B)** : premier essai en échec, affiché comme tel. Deux causes, corrigées :
   - lancé depuis `uv run`, le script héritait du PATH du venv (sans `uv`) et ne trouvait pas le dossier de
     données : l'interface le lui passe désormais (`-DataDir`) ;
   - défaut **préexistant** de `llama-server.ps1` : PowerShell ignore la casse, la table `$ctx` écrasait le
     paramètre `[int]$Ctx` (erreur Hashtable → Int32) ; table renommée `$ctxByModel`.
   Deuxième essai : serveur prêt (`/health` ok) en ~22 s, PID 9992, parent 7552 = lanceur enregistré.
2. **Affichage** : modèle `Qwen3.5-9B-Q4_K_M.gguf`, contexte 32 768, VRAM 5 930 / 8 151 Mio (73 %).
   Avant toute génération : « /metrics : aucune génération depuis le démarrage » + repli journal.
   Après une requête de 128 jetons (28 de prompt) : **43,1 jetons/s en génération, 82,0 en lecture**
   (compteurs `/metrics` : 128 jetons en 2,971 s). Les `timings` de la réponse donnaient 42,7 jetons/s ;
   la cause de cet écart n'a pas été vérifiée. Une seule requête : ce n'est pas un banc de mesure, juste la
   preuve que la lecture fonctionne.
3. **Arrêter** : panneau « Lancé par cette interface (modèle 9b) », PID 9992 ; après confirmation, seul ce
   PID est arrêté. Ensuite : aucun llama-server.exe, port 8080 libre, VRAM 0 Mio, lanceur terminé,
   `llama-ui.json` effacé.

## Choix de design

- **Thème sombre par défaut**, gris ardoise (`#14171c`, cartes `#1b1f26`, bordures `#2a2f38`, texte
  `#e3e6eb` / `#9aa3af`) ; **thème clair** (`#f6f7f9`, `#ffffff`, `#1f2328`). Ni noir ni blanc purs pour
  le fond. Bouton en bas de la barre latérale ; choix mémorisé dans `localStorage` (clé
  `autodebug.theme`), appliqué avant le premier affichage (pas de flash).
- **Un seul accent**, `#4c8dff`, pour les actions, la sélection et le focus. Le texte posé dessus est
  sombre (`#0b1220`, 5,85:1) : le blanc n'atteindrait que 3,3:1. Pour le texte de couleur d'accent (liens,
  étape en cours), une nuance du même bleu, plus claire en sombre (`#6ea3ff`) et plus foncée en clair
  (`#1f5fd1`), assure 4,5:1.
- **États** : palette Okabe-Ito, sûre pour les daltoniens — réussi = bleu-vert + ✓, échec = orange + ✕,
  en cours = accent + rotation lente, en attente = gris + horloge. **Jamais la couleur seule** : chaque
  badge et chaque étape de la frise porte une icône et un mot (et un texte caché pour les lecteurs
  d'écran dans la frise).
- **Contrastes vérifiés**, pas estimés : `autodebug/ui/contrast.py` lit les jetons dans `app.css`, compose
  les fonds translucides et calcule le rapport WCAG pour 15 couples par thème (texte, texte secondaire,
  liens, bouton principal, quatre badges, contour des champs ≥ 3:1). Tous conformes AA ; le test
  `test_contrastes_wcag_aa` échoue si une couleur change et casse un seuil. Deux réglages en sont sortis :
  orange du thème clair foncé à `#9a5200` (le badge « Échec » était à 4,48:1) et contour des champs
  dédié (`--field-border`), car la bordure décorative ne faisait que 1,6:1.
- **Typographie** : Inter 15 px, interligne 1,5 (titres 28 / 22 / 17 px) ; JetBrains Mono pour le code et
  les chemins ; chiffres tabulaires dans les tableaux. Nombres au format français (virgule décimale,
  espace fine pour les milliers).
- **Grille de 8 px**, cartes à coins de 8 px, ombre à peine visible ; au plus trois niveaux de hiérarchie
  (titre de page, titre de carte, texte).
- **Animations** ≤ 200 ms (transitions 160 ms) ; rotation des indicateurs « en cours » ; tout est coupé
  sous `prefers-reduced-motion`.
- **Clavier et ARIA** : lien « Aller au contenu », anneau de focus visible, `aria-current="page"` dans la
  navigation et `aria-current="step"` dans la frise, cartes dépliables en `<details>` natif, résultats
  d'action en `role="status" aria-live="polite"`, jauges en `role="meter"`.
- **Mise en page** : barre latérale de 272 px, contenu centré (1 280 px max), testé à 1366×768.

## Dépendances et licences

Python (dans `pyproject.toml`) :

| Paquet | Version installée | Licence | Rôle |
|---|---|---|---|
| fastapi | 0.165.0 | MIT | serveur web |
| starlette (dép. de FastAPI) | 1.10.0 | BSD-3-Clause | |
| opentelemetry-api (dép. de FastAPI) | 1.45.2 | Apache-2.0 | |
| uvicorn | 0.54.0 | BSD-3-Clause | serveur ASGI |
| jinja2 (déjà présent) | 3.1.6 | BSD-3-Clause | gabarits |
| playwright (extra `uishots`, captures seulement) | 1.65.2 | Apache-2.0 | captures d'écran |
| greenlet (dép. de Playwright) | 3.5.6 | MIT et PSF-2.0 | |

Ressources embarquées (`src/autodebug/ui/static/`, licences copiées à côté) :

| Fichier | Origine | Licence |
|---|---|---|
| `vendor/htmx.min.js` | htmx.org 2.0.4 (npm) | 0BSD (Zero-Clause BSD, famille BSD) |
| `fonts/inter-latin-wght-normal.woff2` | @fontsource-variable/inter 5.1.0 | OFL 1.1 |
| `fonts/jetbrains-mono-latin-wght-normal.woff2` | @fontsource-variable/jetbrains-mono 5.1.0 | OFL 1.1 |

SHA-256 complets :

```
e209dda5c8235479f3166defc7750e1dbcd5a5c1808b7792fc2e6733768fb447  vendor/htmx.min.js
f052ee44c3728dfd23aba8a4567150bc314d23903026fbb6ad089422c2df56af  fonts/inter-latin-wght-normal.woff2
d8188600846f4100acc72730c0576d8abca97ae837c2dbf188362df2fa785d82  fonts/jetbrains-mono-latin-wght-normal.woff2
```

Polices : sous-ensemble « latin » (couvre le français, y compris œ, « », espaces fines), axe de graisse
variable. Icônes : SVG dessinés à la main dans `templates/macros.html` (aucune bibliothèque).

Non retenus : l'extension SSE d'htmx (`htmx-ext-sse`) — son paquet npm ne déclare aucune licence et aucun
fichier de licence n'a été trouvé ; le direct (U2) utilisera `EventSource`, natif du navigateur.
highlight.js (BSD-3), diff2html (MIT) et uPlot (MIT) seront ajoutés en U2 / U4, quand ils servent.

## Tests

`tests/test_ui.py` (49 tests) : toutes les routes, guide en mode `--dev` seulement, menu « bientôt », format de date unique, chemins
(coupure, raccourci, copie), jauges (libellé, alerte à 85 %), boutons selon l'état du serveur et leur
mise à jour hors-bande, confirmation (Annuler focalisé, danger plein), arrêt ciblé (seul le PID du port, jamais `/IM`, refus si
le PID a changé ou n'est pas llama-server.exe, panneau « lancé / pas lancé par l'interface »), vitesse
`/metrics` sur les compteurs cumulés, refus de toute adresse d'écoute autre que 127.0.0.1
(y compris par la CLI), refus d'un `Host` ou d'une `Origin` non locale, absence de toute ressource distante
dans les gabarits, le CSS et les pages rendues, présence des ressources locales, contrastes AA dans les deux
thèmes, couleurs imposées par la charte, lecture de la vitesse dans le journal, « non mesuré » quand une
sonde ne donne rien. Le test d'anti-fuite de l'écran d'analyse arrive avec cet écran (U2).
