# Interface graphique d'autodebug

Branche `ui`. Interface web **100 % locale et hors ligne** : FastAPI + Jinja2 côté serveur, HTMX pour
l'interactivité, CSS écrit à la main, polices et scripts embarqués dans `src/autodebug/ui/static/`.

## Lancer

```powershell
python -m uv run autodebug ui            # http://127.0.0.1:8765
python -m uv run autodebug ui --port 8770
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
| U2 | Analyse en direct + rapport final (bugs jouets) | à faire (feu vert attendu) |
| U3 | Historique + relecture | à faire |
| U4 | Résultats d'évaluation | à faire |
| U5 | Nouvelle analyse sur tâche de tuning (Podman), finitions, accessibilité | à faire |

## Écrans (U1)

| Écran | Route | Rôle |
|---|---|---|
| Système | `/systeme` | llama-server (état, modèle, contexte, vitesse), GPU (VRAM, utilisation, température, pilote), machine Podman, espace disque ; démarrer / arrêter llama-server. Actualisation toutes les 15 s |
| Guide de style | `/guide` | Page interne : tous les composants, et le tableau des contrastes WCAG calculé en direct |
| Autres | `/`, `/analyse`, `/historique`, `/resultats` | Page d'attente indiquant la phase prévue |

Sondes de l'écran Système (`autodebug/ui/system.py`), toutes avec un délai court, lancées en parallèle :

- **llama-server** : `GET /health` puis `/props` (nom du modèle, contexte). llama-server n'expose pas de
  vitesse en direct sans `--metrics` : la vitesse affichée est celle du **dernier appel journalisé**
  (champ `timings` des journaux JSONL de `data/logs/`), avec le nom du journal et la date. Sans journal :
  « non mesuré ».
- **GPU** : `nvidia-smi --query-gpu=…`. **Podman** : `podman machine list --format json`.
  **Disque** : lecteur du dossier de données ; alerte sous 20 Go libres.
- **Démarrer** lance `scripts\llama-server.ps1 -Model 2b|9b` détaché (journal `data/logs/llama-ui.log`) ;
  refusé si un serveur répond déjà. **Arrêter** tue les processus `llama-server.exe` après confirmation
  (avertit qu'une évaluation en cours perdrait son LLM).

## Captures

Générées par `python -m uv run --extra uishots python -m scripts.ui_screenshots` (Playwright, Edge ou
Chrome déjà installé : aucun Chromium téléchargé). Format 1366×768, pleine page, dans `docs/ui/`.

| Écran | Sombre | Clair |
|---|---|---|
| Système | ![](ui/systeme-sombre.png) | ![](ui/systeme-clair.png) |
| Guide de style | ![](ui/guide-sombre.png) | ![](ui/guide-clair.png) |
| Écran en attente | ![](ui/en-attente-sombre.png) | ![](ui/en-attente-clair.png) |

Les valeurs de l'écran Système sur les captures sont celles de la machine au moment de la capture
(llama-server arrêté à ce moment-là).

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
- **Mise en page** : barre latérale de 240 px, contenu centré (1 280 px max), testé à 1366×768.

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

`tests/test_ui.py` (29 tests) : toutes les routes, refus de toute adresse d'écoute autre que 127.0.0.1
(y compris par la CLI), refus d'un `Host` ou d'une `Origin` non locale, absence de toute ressource distante
dans les gabarits, le CSS et les pages rendues, présence des ressources locales, contrastes AA dans les deux
thèmes, couleurs imposées par la charte, lecture de la vitesse dans le journal, « non mesuré » quand une
sonde ne donne rien. Le test d'anti-fuite de l'écran d'analyse arrive avec cet écran (U2).
