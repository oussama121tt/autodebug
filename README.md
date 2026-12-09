# autodebug

Agent de débogage **local et open source** pour dépôts Python. À partir d'une description de bug et d'un dépôt (dossier local ou lien GitHub public), il :

1. indexe le code (symboles tree-sitter, graphe d'appels, BM25) ;
2. écrit un test qui reproduit le bug et le fait valider par un juge local ;
3. localise fichier et fonction (BM25 + pile d'appels + SBFL) et explique la cause ;
4. propose des patchs SEARCH/REPLACE, les valide (reproduction + non-régression) et rend un rapport.

Pipeline LangGraph : `ingest_issue → index_repo → reproduce → localize → explain → generate_patches → validate → select → report`.
« A1 » = ce pipeline ; « A0 » = baseline mini-swe-agent, même modèle. Le modèle est **Qwen3.5-9B Q4_K_M** servi localement par llama.cpp ; les tests de conteneur tournent sous Podman. Aucune API LLM distante, aucun GPU loué.

> État : final terminé (**80/80** tâches), agent gelé au tag `gel-agent`, configuration `secours,fenetres`. Branches d'intégration : `f-github` (entrée de dépôt), `f-figures` (figures), `f-resultats` (rédaction), `f-integration` (fusion d'essai, **non fusionnée dans `main`**). Voir `docs/REPRISE.md`, `docs/rapport/rapport.md` et `docs/rapport/sections_resultats.md`.

## Contraintes

- Windows 11 natif, Python 3.12, Git avec `core.autocrlf=false` et `core.longpaths=true`. Pas de distribution WSL.
- Podman Desktop (Apache 2.0) en mode **rootful** pour les images Linux de test ; rien d'autre.
- Tout en local : llama.cpp + GGUF téléchargés depuis les dépôts officiels, vérifiés par SHA-256 (`assets.lock`).
- `data\` (données lourdes, rapports, journaux) et `.venv\` sont ignorés par Git. `AUTODEBUG_DATA_DIR` dans `.env.local` permet de déplacer `data\` ; laisser vide pour utiliser `data\`.
- Fins de ligne LF (`.gitattributes`). Ne pas déplacer `.venv\` (chemins absolus).

## Installation (Windows 11)

```powershell
git config --global core.autocrlf false
git config --global core.longpaths true

# uv s'appelle par python -m uv sur cette machine ; si uv n'est pas installé : pip install --user uv
python -m uv --version
# Si uv signale une erreur de liens physiques (os error 396) : définir UV_LINK_MODE=copy (variable utilisateur)

git clone https://github.com/oussama121tt/autodebug.git
cd autodebug
python -m uv sync --extra dev --extra eval --extra sandbox --extra baseline
```

Vérification de la machine et du code :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1          # -NoGpuExpected si pas de NVIDIA
python -m uv run ruff check .
python -m uv run pytest -q
```

### llama.cpp et modèles

Les binaires et les GGUF sont annoncés/verrouillés dans `assets.lock` et téléchargés par `scripts/fetch_assets.py` (groupe `n1` : binaire CUDA + 2B ; groupe `n2` : 9B).

```powershell
python -m uv run python -m scripts.fetch_assets --dry-run
python -m uv run python -m scripts.fetch_assets --groupe n1 --yes
python -m uv run python -m scripts.fetch_assets --groupe n2 --yes
powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b
# /health doit répondre {"status":"ok"} sur http://127.0.0.1:8080
```

`scripts\llama-server.ps1` accepte `-Ctx 16384` et `-Metrics` (l'interface ajoute `-Metrics -DataDir <données>`). Le pilote NVIDIA doit être ≥ 580 pour le binaire CUDA 13.x. L'onglet Système de l'interface peut démarrer/arrêter le serveur (uniquement le PID qui écoute sur 8080).

### Podman

```powershell
podman machine init
podman machine set --rootful          # obligatoire : mem_limit échoue en rootless
podman machine start
podman run --rm quay.io/podman/hello
```

En mode rootful, les images pullées auparavant en rootless ne sont plus visibles : les retélécharger. Si le pipe Docker manque (« API forwarding not available »), supprimer `%LOCALAPPDATA%\Temp\podman\podman-machine-default-api.sock`, puis `podman machine stop` / `podman machine start`. Réversible avec `podman machine set --rootless`.

## Interface et deux façons d'entrer un dépôt

Interface historique (bugs jouets, écrans Système / Nouvelle analyse / Analyse en direct / Rapport) :

```powershell
python -m uv run autodebug ui                 # http://127.0.0.1:8765, 127.0.0.1 seulement
python -m uv run autodebug ui --dev           # guide de style /guide visible
```

Interface avec entrée de dépôt (trois modes : « Bug jouet », « Dossier local », « Lien GitHub ») :

```powershell
python -m uv run autodebug-entree ui
```

**Option A — dossier local :**

```powershell
python -m uv run python -m autodebug_entree.cli run --repo-path C:\chemin\vers\depot --issue "description du bug"
```

Si le dossier a déjà un `.git`, il est utilisé tel quel. Sinon il est **copié** dans `data\inputs\<nom>\` ; le `git init` et le commit initial sont faits sur la copie, jamais sur l'original (contenu et absence de `.git` vérifiés avant/après par test).

**Option B — lien GitHub public :**

```powershell
python -m uv run python -m autodebug_entree.cli run --repo-url https://github.com/proprietaire/depot --issue "description du bug"
python -m uv run python -m autodebug_entree.cli run --repo-url https://github.com/proprietaire/depot --ref main --issue "description du bug"
```

Clone superficiel (`--depth 1 --no-tags`) dans `data\inputs\<propriétaire>-<dépôt>\`, puis historique remplacé par un commit initial sans `remote`. `--ref` accepte branche, tag ou empreinte de commit. HTTPS public uniquement, ≤ 500 Mo ; ni dépôt privé/authentifié, ni jeton dans l'URL, ni sous-modules, ni historique complet. Un clone réussi ne garantit **pas** que l'environnement du dépôt soit pris en charge. Détails : `docs/github_input.md`.

Commandes historiques inchangées : `python -m uv run autodebug index <depot>`, `... search <depot> "<requete>" -k 10`, `autodebug --version`.

## Résultats et documents utiles

- Rapport principal : `docs/rapport/rapport.md` ; sections résultat du final : `docs/rapport/sections_resultats.md` ; diapositives : `docs/rapport/diapos_brouillon.md`.
- Figures : `docs/rapport/figures/README.md` (mapping des 17 diapositives). Commande unique :
  `python -m uv run --extra figures python docs/rapport/figures/generer_toutes.py`.
- Interface et captures : `docs/ui.md`, `docs/ui/*.png`.
- Scénario de soutenance (5 min) : `docs/demo.md`.
- Journal et décisions : `docs/REPRISE.md`, `docs/analyse_prevue.md`, `docs/gel_agent.json`.

## Limites connues

- **Final** : A1 résout 0/79 tâches (règle ajustée), A0 3/79 (4 %, Wilson 95 % 1–11 %), McNemar p = 0,25. Reproduction A1 : 22/79 ; Acc@5 fichier 58/79 contre 57/79 pour BM25 seul ; fonction 37/79 contre 34/79. Aucun patch sélectionné (88 candidats, 62 distincts). 41 exécutions de A0 sont coupées par le contexte 32k. `[À COMPLÉTER — diagnostic]` et `[À COMPLÉTER — T3']` dans `docs/rapport/sections_resultats.md`.
- **Ablation** arrêtée à 0 tâche terminée : aucun chiffre d'ablation publié. `dev_easy` et le final utilisent des installations différentes : taux d'environnements valides non comparables.
- **Environnements** : 79/80 valides (73 stricts) ; l'invalide télécharge `tiktoken` hors ligne. Un dépôt GitHub arbitraire peut exiger des paquets système ou une version de Python absents de l'image.
- **Agent** : recherche dense non disponible (`DenseUnavailable`) ; graphe d'appels approximatif (résolution par identifiant, pas d'analyse de types) ; pas de modification des prompts ni de `src/autodebug/` depuis le gel, sauf bug d'infrastructure documenté.
- **Interface** : U3 (historique/relecture), U4 (résultats) et U5 (tâches de tuning, finitions) restent à faire ; les captures `docs/ui/` datent de U1/U2.
- **Règle de publication** : ne jamais inventer un chiffre ; écrire « non mesuré ». Aucune conclusion par dépôt isolé ni par sous-groupe de moins de 10 tâches.

## Licence

MIT (proposée, à confirmer par le chef de projet).
