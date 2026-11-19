# autodebug

Agent de débogage autonome : à partir d'une issue GitHub et d'un dépôt Python, il indexe le code,
écrit un test qui reproduit le bug, localise le code fautif, explique la cause racine et propose
un patch validé par le test de reproduction et les tests de non-régression.

> État : **semaine 1, tâche J1 (squelette)**. Voir `docs/avancement.md` quand il existera (J4).

## Contraintes

- Windows natif. Podman Desktop (Apache 2.0) pour les images de test Linux, rien d'autre.
- Open source uniquement, tout en local : aucune API LLM distante, aucun GPU loué.
- Python 3.12, Git avec `core.autocrlf=false` et `core.longpaths=true`.
- Fins de ligne : `* text=auto eol=lf` (voir `.gitattributes`).
- Réglages propres à une machine : dans `.env.local` (ignoré par Git, jamais versionné).

## Mise en place

Prérequis : Git, Python 3.12 (ou `uv`), et, pour les tests de conteneur plus tard, Podman.

```powershell
# 1. Vérifier la machine (ajouter -NoGpuExpected sur une machine sans GPU NVIDIA)
powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1 -NoGpuExpected

# 2. Créer l'environnement virtuel et installer le projet avec ses outils de dev
uv sync --extra dev

# 3. Vérifier le code et les tests
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Sans `uv` : `py -3.12 -m venv .venv`, puis `.venv\Scripts\pip install -e .[dev]`.

## Commandes

```powershell
uv run autodebug --version
```

Les sous-commandes `index` et `search` arrivent avec la fonctionnalité 1 (J3).

## Structure

```
src/autodebug/   code du paquet (config, llm, sandbox, graph, report, cli, ...)
scripts/         check_env.ps1 et scripts d'exploitation Windows
tests/           tests pytest (marqueur `gpu` pour ce qui exige le GPU)
```

Marqueur `gpu` : les tests qui exigent le GPU et le serveur LLM sont marqués et ne tournent
pas sur la machine temporaire (`uv run pytest -m "not gpu"`).

## Licence

MIT (proposée, à confirmer par le chef de projet).
