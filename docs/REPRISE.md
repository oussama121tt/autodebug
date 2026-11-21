# Reprise — après redémarrage (pilote NVIDIA + Podman)

Document écrit avant l'arrêt de la machine. État au 21 novembre 2026.

## 1. État à l'arrêt

- Dépôt : `C:\dev\autodebug` (hors OneDrive). Branche `main`, HEAD `0067093`, à jour avec `origin/main`.
- Aucune modification non commitée. Aucun fichier ignoré hors `.venv/`.
- Aucun processus de ce projet en cours (pas de téléchargement, pas de script, pas de `llama-server`).
- **Travail N1 : aucun.** Aucun fichier, commit ou branche N1 n'existe dans le dépôt, donc rien à committer en « N1 partiel ».

## 2. Ce qui est fait (sur cette machine)

- Clone dans `C:\dev\autodebug`, `core.autocrlf=false`, `core.longpaths=true`.
- Ancienne copie dans OneDrive supprimée (elle était identique à `origin/main`).
- `uv` 0.13.9 installé avec `pip install --user uv` (il n'était pas installé avant).
- `uv sync --extra dev --extra eval` : OK, `.venv` créé.
- `uv run ruff check .` : OK. `uv run ruff format --check .` : OK (64 fichiers).
- `uv run pytest -q` : 102 passés, 1 ignoré (`test_llm_integration`, pas de `llama-server`).
- Hash des six ensembles figés vérifiés : tous conformes (`eval/sets/`).

## 3. Ce qui reste (à faire après redémarrage)

Bloquants pour T2 et T4 :

| Élément | Constat | Action | Droits |
|---|---|---|---|
| Pilote NVIDIA | 573.24, `check_env` exige ≥ 580 (RTX 50) | Mettre à jour, redémarrer | Manuel (nvidia.com) |
| Podman | Absent | `winget install -e --id RedHat.Podman-Desktop`, puis `podman machine start` | Probablement admin |
| Chemins longs Windows | Désactivés | `reg add HKLM\SYSTEM\CurrentControlSet\Control\FileSystem /v LongPathsEnabled /t REG_DWORD /d 1 /f`, puis redémarrer | Admin |

Données et binaires hors Git (non téléchargés) :

- Démo : `uv run python -m scripts.prepare_demo` (réseau, ~10 Mo).
- Clones synthétiques `data/synth/repos` + venvs : commits figés dans `eval/synth/repos.json`. Pas de script de clonage trouvé.
- Cas `eval/synth/cases/` : commande de régénération non trouvée. À clarifier.
- Binaires llama.cpp (`data\tools\llama-cpp\llama-server.exe`) : pas de script de téléchargement dans le dépôt.
- Modèle `data\llm\Qwen3.5-2B-Q4_K_M.gguf` (~1,5 Go, estimation) : pas de script trouvé.

## 4. Commandes à relancer après redémarrage

```powershell
cd C:\dev\autodebug
powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1      # sans -NoGpuExpected : doit passer
uv sync --extra dev --extra eval
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

Ne **pas** lancer sans contrôle :

- `uv run python -m eval.inventory` : réécrit `eval/sets/`.
- `uv run python -m eval.synth.build_synth60` : réécrit `eval/sets/synth60.txt` et a une date limite fixe.

## 5. Décisions déjà prises

1. Le projet vit hors OneDrive (`C:\dev\autodebug`) pour éviter la synchronisation des venvs, caches et modèles.
2. Les ensembles figés ne sont pas régénérés : seuls les hash sont vérifiés.
3. Aucune installation système (pilote, Podman, clés de registre) n'a été faite sans validation du chef de projet.
4. Mesures publiées uniquement avec « non mesuré » si absentes ; pas de chiffre inventé.
5. Mesure de localisation par défaut : v1 (symboles seuls) ; v4 (tests exclus) est documentée comme option de la mesure.

## 6. Programme N1 → N2 → N3

Programme reçu du chef de projet. Feu vert requis après N3.

**N1 — Robustesse et reproductibilité** (ne nécessite ni le nouveau pilote ni Podman)

1. Protection des ensembles figés : `eval/inventory.py` et le constructeur de synth60 refusent d'écraser un fichier existant de `eval/sets/` dont le hash diffère, sauf avec `--force` explicite. Retirer la date limite codée en dur (02:00) du constructeur : elle devient un paramètre. Tests unitaires.
2. `scripts/fetch_assets.py` : télécharge, avec version épinglée, SHA-256 vérifié et taille annoncée avant :
   - binaire llama.cpp Windows CUDA (build épinglé, compatible RTX 50) ;
   - GGUF : Qwen3.5-2B Q4_K_M, Qwen3.5-9B Q4_K_M, Qwen3.6-35B-A3B IQ3 (UD), Qwen3-Embedding-0.6B (dépôts officiels Qwen ou Unsloth).
   Utiliser `huggingface_hub` ou `curl.exe`, jamais `Invoke-WebRequest`. Écrire les hash obtenus dans un fichier `assets.lock` versionné.
   Pour l'instant, ne télécharger que le binaire et le 2B ; 9B et 35B viendront en N2.
3. `eval/synth/materialize.py` : régénère `eval/synth/cases/` de façon déterministe à partir de `eval/synth/repos.json` (commits figés) et des mutants acceptés du journal. Vérifier que la liste correspond à `synth60.txt` (hash `bd55ec0b…231e`) et que chaque cas reproduit les échecs de son `meta.json`. Le lancer.
4. Lancer `scripts.prepare_demo`.
5. `docs/avancement.md` : mettre à jour la section « Machine » (Legion), sans toucher aux résultats existants.

Commit + push + résumé.

**N2 — T2, mesures de vitesse GPU** (après le redémarrage du chef de projet et un `check_env` OK)

- Télécharger 9B et 35B-A3B via `fetch_assets`.
- `llama-bench` : 9B entièrement sur le GPU ; 35B-A3B en balayant `--n-cpu-moe` ; `--flash-attn on`, cache KV `q8_0`.
- Tableau : tokens/s en lecture et en génération à 4k et 32k de contexte, VRAM, RAM. Réglage retenu pour chaque modèle, dans `scripts/llama-server.ps1`.

**N3 — Validation GPU du prototype**

- `test_llm_integration` contre llama-server GPU (9B).
- Toybugs avec les critères v2 et le 9B : tableau v1 (2B CPU) / v2 (9B GPU) + colonne « corrige vraiment (test caché) ».
- Une démo en direct (`demo_e2e.ps1`) avec le 9B : durée et résultat.
- Pilote synth60 (15 cas) relancé avec le 9B : tableau 2B CPU / 9B GPU, IC 95 %.

**Décisions du chef de projet (session de reprise)**

- Le dépôt reste dans `C:\Users\toumi\OneDrive\Bureau\autodebug` (choix explicite, remplace la décision 1 ci-dessus). Risque connu : synchronisation OneDrive du `.venv`, des caches et des modèles.
- Podman : `podman machine init` puis `start` (réglages par défaut) autorisés ; annoncer la taille du téléchargement ; vérifier avec `podman run --rm quay.io/podman/hello`.
- Pilote NVIDIA : mis à jour par le chef de projet, puis redémarrage. N2 attend ce redémarrage ; N1 non.

## 7. Questions ouvertes

- Ce que désignent M1 à M4 : aucun commit de ce nom n'existe.
- Où se trouve le programme N1 → N2 → N3 (texte à coller ici).
- Commande de régénération de `eval/synth/cases/` et des clones synthétiques.
- Source des binaires llama.cpp et du GGUF : réglée, voir `assets.lock` et `scripts/fetch_assets.py` (groupes n1, n2, embed).

## 8. État au push (21 novembre 2026, avant redémarrage du chef de projet)

**N1 : points 1, 2, 4, 5 faits et poussés. Point 3 en cours.**

| Point | État |
|---|---|
| 1. Protection des ensembles figés (`--force`, date limite en paramètre) | Fait. Tests : `tests/test_frozen_guard.py` |
| 2. `scripts/fetch_assets.py` + `assets.lock` | Fait. Groupe n1 téléchargé et vérifié (SHA-256) : `data/tools/llama-cpp/` (b12599 CUDA 13.5 + cudart), `data/llm/Qwen3.5-2B-Q4_K_M.gguf`. Groupes n2 (9B, 35B) et embed non téléchargés |
| 3. `eval/synth/materialize.py` | **Fait.** Cause : fins de ligne. Le clone de boltons doit être en `core.autocrlf=true` (LF : ligne de base 1 échec, `boltons-001` 9 échecs ; CRLF : 620 réussis, `boltons-001` 5 échecs). Réglage figé dans `eval/synth/repos.json` (`checkout.autocrlf`), appliqué par `materialize.py`. Régénération : **15/15 cas valides**, liste = `synth60.txt`. `eval/synth/cases/` reste non commité (décision de `docs/synthetique.md`) |
| 4. `scripts.prepare_demo` | Fait : `data/demo/urllib3` au commit de base `e94224931feddf9e12bb25452bf0d0c21da8a7e0` |
| 5. `docs/avancement.md`, section Machine | Fait |

**Podman : bloqué par WSL.** `podman machine init` a téléchargé l'image `quay.io/podman/machine-os:6.1` (65 couches, ~0,89 Go) puis échoué à l'import WSL (« Le Sous-système Windows pour Linux n'est pas installé »). À faire en administrateur : `wsl --install --no-distribution` (sans Ubuntu), mise à jour du pilote NVIDIA, redémarrage. Après redémarrage : `podman machine init` (l'image est déjà en cache), `podman machine start`, `podman run --rm quay.io/podman/hello`.

**Pilote NVIDIA** : 573.24 au moment de la mesure. 580 minimum pour RTX 50. Mise à jour par le chef de projet. N2 attend ce redémarrage.

**Configuration Git globale** : `core.autocrlf=false` et `core.longpaths=true` ont été écrits dans `~/.gitconfig` pendant la reprise (commande `git config --global`). Valeur précédente inconnue. À vérifier, car l'ancien PC avait `autocrlf=true` en global.

**Données locales (non versionnées, `data/` ignoré)** : `data/synth/repos/boltons` (clone à `d31d821`, LF), `data/synth/venv-boltons`, `data/tools/llama-cpp/`, `data/llm/`, `data/demo/urllib3/`.
