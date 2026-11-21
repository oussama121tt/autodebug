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

**Non reçu dans la session.** Le texte du programme N1 → N2 → N3 n'est pas dans le contexte de travail ni dans le dépôt. À compléter ici par le chef de projet :

- N1 : _(à compléter)_
- N2 : _(à compléter)_
- N3 : _(à compléter)_

## 7. Questions ouvertes

- Ce que désignent M1 à M4 : aucun commit de ce nom n'existe.
- Où se trouve le programme N1 → N2 → N3 (texte à coller ici).
- Commande de régénération de `eval/synth/cases/` et des clones synthétiques.
- Source des binaires llama.cpp et du GGUF.
