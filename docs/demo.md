# Démonstration de soutenance — 5 minutes

## Commandes qui marchent (vérifiées le 09/12/2026)

Sur ce poste, Windows bloque les lanceurs `.exe` que `uv sync` recrée (`autodebug.exe`,
`autodebug-entree.exe`, `pytest.exe` : « Failed to spawn … os error 4551 », stratégie de contrôle
des applications). **Contournement : toujours passer par `python -m <module>`**, jamais par le
lanceur ; `scripts\demo_e2e.ps1` appelle le lanceur et échoue donc ici. Depuis la racine du dépôt,
PowerShell :

```powershell
# 1. Serveur LLM (fenêtre à part), puis attendre {"status":"ok"} (~20 s)
powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b
Invoke-RestMethod http://127.0.0.1:8080/health

# 2. Pipeline en direct sur le jouet (17,9 s le 09/12 ; rapport data\reports\bug_units_kib.md)
python -m uv run python -m autodebug.cli e2e tests\fixtures\toybugs\bug_units_kib --journal data\logs\e2e_bug_units_kib.jsonl

# 3. Interface historique (suivi en direct, rapport, système) : http://127.0.0.1:8765
python -m uv run python -m autodebug.cli ui

# 4. Interface d'entrée (Bug jouet, Dossier local), même port : arrêter la 3 avant (Ctrl+C)
python -m uv run python -m autodebug_entree.cli ui

# Plan B sans LLM : rejeu du journal enregistré
python -m uv run python -m autodebug.cli e2e tests\fixtures\toybugs\bug_units_kib --replay data\logs\e2e_bug_units_kib.jsonl
```

### Vue « pipeline » (vérifiée le 10/12/2026) : l'écran à montrer pendant la démo

```powershell
# Vue simple : les 5 étapes de haut en bas, leur résultat, « Ce que fait l'agent » en bas à droite
python -m uv run python -m autodebug_entree.cli pipeline
# puis ouvrir http://127.0.0.1:8765/ (même port que 3 et 4 : arrêter celles-ci avant)
```

Sur la page : Source « Bug jouet », `bug_units_kib` (présélectionné), puis l'un des deux modes.

- **En direct (plan A)** : nécessite l'étape 1 (llama-server). Essais du 10/12 avec le 9B :
  18 s et 16 s, 5 étapes ✓, correctif VÉRIFIÉ.
- **Rejeu (plan B, sans modèle)** : choisir une analyse enregistrée dans la liste (la plus récente
  en tête). Les réponses du modèle sont relues, les tests sont réellement exécutés. Essais du
  10/12 : `bug_units_kib` en 7 à 11 s, `bug_none_name` en 6 à 8 s, 5 étapes ✓.

Un journal `data\logs\e2e_<cas>.jsonl` contient toutes les analyses `e2e --journal` mises bout à
bout ; la liste les présente séparément (écart de plus de 2 min entre deux appels) et le rejeu ne
relit que celle qui est choisie. Ce n'est pas le cas du `--replay` de la commande `e2e`, qui prend
les premières réponses du fichier, même quand elles viennent d'analyses différentes.

Design v3 (10/12, reprise de `docs/ui/maquette_pipeline.html`) : captures
`docs/ui/pipeline_v3_*.png` (accueil, étape en cours, fin, fenêtre agent ouverte), en direct 9B
et en rejeu sur `bug_units_kib` et `bug_none_name`. Bandeau du modèle lu sur llama-server
(`/props`) ; en rejeu, « Rejeu enregistré (sans LLM) ».

Captures précédentes : `docs/ui/pipeline_accueil.png`, `pipeline_debut.png`, `pipeline_milieu.png`,
`pipeline_fin.png`, `pipeline_agent.png` (direct 9B), `pipeline_rejeu_kib_*.png` et
`pipeline_rejeu_none_*.png` (rejeux).

Les interfaces écoutent toutes sur `127.0.0.1:8765` : en lancer une seule à la fois. Tests :
`python -m uv run python -m pytest -q`. Dans le déroulé ci-dessous, remplacer chaque
`uv run autodebug …`, `uv run autodebug-entree …` et `scripts\demo_e2e.ps1` par la ligne
correspondante ci-dessus.

Objectif : montrer le pipeline **complet** sur un bug jouet réellement joué en direct auparavant, puis montrer le rapport et les deux entrées de dépôt. **Aucune mesure nouvelle** n'est faite pendant la démo. Le scénario ci-dessous n'a **pas été exécuté** pendant sa rédaction (GPU occupé) : les durées sont celles des essais déjà consignés dans `docs/avancement.md` et `docs/ui.md`.

## Cas choisi : `bug_units_kib`

C'est le cas par défaut de `scripts\demo_e2e.ps1`, et l'un des deux jouets pour lesquels un **direct complet** est documenté : `demo_e2e.ps1 -Case bug_units_kib` avec le 9B, statut `termine`, **24,6 s**, rapport `data\reports\bug_units_kib.md` (à l'époque `C:\dev\autodebug-data\reports\bug_units_kib.md`, voir `docs/avancement.md` ligne 201). L'autre est `bug_pagination`, joué via l'interface en 23 s (`docs/ui.md`, paragraphe « Essai réel ») ; il sert de plan B. Le rejeu hors ligne de `bug_units_kib` a aussi été vérifié : **42 s**, statut « terminé », candidat principal `pkg/sizes.py :: to_bytes` (`docs/synthetique.md`, § K7). Le dossier du cas est `tests\fixtures\toybugs\bug_units_kib\` (présent dans le dépôt).

## Pré-requis (à faire avant la soutenance, `data\` est ignoré par Git)

```powershell
cd C:\Users\toumi\OneDrive\Bureau\autodebug
python -m uv sync --extra dev --extra eval --extra sandbox --extra baseline
python -m uv run python -m scripts.fetch_assets --groupe n1 --yes
python -m uv run python -m scripts.fetch_assets --groupe n2 --yes
```

`fetch_assets` vérifie les SHA-256 de `assets.lock`. Une fois le modèle et le binaire présents, la démo elle-même **ne demande aucun réseau**.

## Déroulé (5 min)

| Minute | Commande / action exacte | Durée attendue | Ce qu'on montre à l'écran |
|---|---|---|---|
| 0:00–0:30 | Ouvrir `README.md`, énoncer : index → reproduction → localisation → explication → patch validé. | 30 s (parole) | Le paragraphe d'introduction du README, puis le pipeline en 8 étapes. |
| 0:30–1:15 | `powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b` puis `Invoke-RestMethod http://127.0.0.1:8080/health` | Chargement du modèle : **non mesuré** dans les sources ; sonde : ≤ 3 s (`TimeoutSec 3` dans `demo_e2e.ps1`). Prévoir cette fenêtre. | La fenêtre PowerShell du serveur, puis `{"status":"ok"}` dans la console. |
| 1:15–1:30 | `powershell -ExecutionPolicy Bypass -File scripts\demo_e2e.ps1 -Case bug_units_kib` | Lancement immédiat | Le message `== Pipeline en direct sur bug_units_kib` et le chemin du journal `data\logs\e2e_bug_units_kib.jsonl`. |
| 1:30–2:00 | Laisser tourner ; ne rien taper. | **24,6 s mesurées** sur ce cas (`docs/avancement.md`). Répartition observée sur un autre jouet en direct, à titre d'ordre de grandeur : reproduire 6,6 s, localiser 2,8 s, expliquer 4,4 s, générer 2,6 s, valider 5,5 s (`docs/ui.md`, essai `bug_pagination`). | Le défilement des étapes et la ligne finale `Duree totale : … s`. Insister sur la reproduction valide puis le patch validé. |
| 2:00–2:45 | Ouvrir `data\reports\bug_units_kib.md` (ou `Get-Content data\reports\bug_units_kib.md`). | 45 s (parole) | Verdict, emplacement `pkg/sizes.py :: to_bytes`, cause, diff du patch retenu, test de reproduction et non-régression, durées. |
| 2:45–3:30 | `python -m uv run autodebug ui`, ouvrir `http://127.0.0.1:8765/analyse/<id>` ; écran Système avant/après si le temps le permet. | 45 s | Frise des 8 étapes en direct et jauges Système (llama-server, GPU, Podman, disque). Ne pas arrêter le serveur pendant la démo. |
| 3:30–4:30 | `python -m uv run autodebug-entree ui`, onglet « Nouvelle analyse » ; montrer « Bug jouet » et « Dossier local » sans lancer d'analyse. | 60 s (parole) | Les champs « Dossier local » (chemin + issue). Rappeler : dossier sans `.git` copié dans `data\inputs\<nom>\`, original inchangé. Ne pas montrer « Lien GitHub » (non validé de bout en bout, rapport § 3.3). |
| 4:30–5:00 | Fermer par les limites. | 30 s (parole) | `docs/rapport/sections_resultats.md` : 0/79 résolu pour A1, 22/79 reproductions, aucun patch sélectionné, 41/79 A0 tronqués à 32k. Annoncer le diagnostic (aucun des 88 candidats ne résout à l'oracle, `docs/diagnostic_final.md`) et T3' (2B + LoRA 5/39 contre 2B 6/39, p = 1,0 ; 9B 17/39, `eval/results/t3/t3_stats.md`). |

Commande de la ligne « 1:15 » seule, si l'on veut aller droit au but :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo_e2e.ps1 -Case bug_units_kib
```

## Répétition du plan A (09/12/2026, 13:10)

Plan A joué une fois en entier sur ce poste, 9B sur GPU :

- `scripts\llama-server.ps1 -Model 9b` : `{"status":"ok"}` après **20 s**.
- `scripts\demo_e2e.ps1 -Case bug_units_kib` : **refusé par Windows** avant tout calcul. La stratégie
  de contrôle des applications bloque les lanceurs `.exe` recréés par `uv sync` (`autodebug.exe`,
  `pytest.exe` : « Failed to spawn … os error 4551 »). Commande équivalente, mêmes arguments que le
  script :
  `python -m uv run python -m autodebug.cli e2e tests\fixtures\toybugs\bug_units_kib --journal data\logs\e2e_bug_units_kib.jsonl`
  → statut **termine** en **17,9 s** (24,6 s dans `docs/avancement.md`) ; reproduction au
  1er essai ; candidat `pkg/sizes.py :: to_bytes` ; cause « KIB vaut 1000 au lieu de 1024 »
  (`pkg/sizes.py:8`) ; patch **greedy-t0 vérifié par reproduction** ; rapport
  `data\reports\bug_units_kib.md`. L'ancien journal est gardé sous
  `e2e_bug_units_kib.jsonl.avant_demo_0912`.
- `autodebug ui` (via `python -m autodebug.cli ui`) : HTTP 200 sur `http://127.0.0.1:8765/`.
- `autodebug-entree ui` : **plantait au démarrage** (`RecursionError` : la fabrique d'entrée
  s'appelait elle-même après le remplacement fait par `cmd_ui`). Corrigé dans
  `src/autodebug_entree/ui_app.py` (hors gel), test de non-régression ajouté
  (`tests/test_github_interface.py::test_create_app_apres_remplacement_par_cmd_ui`) ; ensuite
  HTTP 200, formulaire servi.

**Le jour J, si les `.exe` restent bloqués** : remplacer `uv run autodebug …` par
`python -m uv run python -m autodebug.cli …`, et `autodebug-entree ui` par
`python -m uv run python -m autodebug_entree.cli ui`.

## Plan B

**Réseau absent.** Rien à lancer : le modèle, le binaire llama.cpp et le cas jouet sont locaux. Si les pré-requis n'ont pas été téléchargés avant, ne pas tenter `fetch_assets` pendant la soutenance ; passer directement aux captures versionnées ci-dessous.

**GPU absent ou llama-server indisponible.** Rejeu sans LLM, à partir du journal déjà enregistré :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo_e2e.ps1 -Case bug_units_kib -Replay
```

Durée vérifiée : **42 s**, statut « terminé », candidat `pkg/sizes.py :: to_bytes`, aucun appel LLM (`docs/synthetique.md`, § K7). Le journal complet est `data\logs\e2e_bug_units_kib_v4.jsonl` ; l'ancien journal (échecs de reproduction) est conservé sous `e2e_bug_units_kib_echec_reproduce_run1.jsonl`. Si `data\` n'a pas été apporté sur la machine de soutenance, le rejeu affiche « Journal absent » et quitte : utiliser les captures.

**Ni GPU, ni données locales.** Montrer uniquement des fichiers versionnés, sans rien exécuter :

- `docs/ui/systeme-clair.png`, `docs/ui/nouvelle-clair.png`, `docs/ui/analyse-direct-clair.png`, `docs/ui/rapport-clair.png` (captures U1/U2, 1366×768) et leurs variantes sombres ;
- `docs/ui.md`, paragraphe « Essai réel (22/11/2026, 13:05) » : `bug_pagination`, **23 s**, 5 appels LLM, première cause `pkg/pagination.py:8`, 2 patchs valides, `greedy-t0` retenu, **VÉRIFIÉ** — c'est un essai d'interface, pas une mesure ;
- `docs/rapport/sections_resultats.md` pour les chiffres du final et `docs/rapport/figures/README.md` pour les 16 figures déjà générées (PNG + SVG).

Ne jamais présenter le rejeu ou une capture comme une exécution en direct, et ne pas inventer de durée absente des fichiers cités.
