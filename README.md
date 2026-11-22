# autodebug

Agent de débogage autonome : à partir d'une issue GitHub et d'un dépôt Python, il indexe le code,
écrit un test qui reproduit le bug, localise le code fautif, explique la cause racine et propose
un patch validé par le test de reproduction et les tests de non-régression.

> État : **semaine 1, J4 (démo et avancement)**. Voir `docs/avancement.md`.

## Contraintes

- Windows natif. Podman Desktop (Apache 2.0) pour les images de test Linux, rien d'autre.
- Open source uniquement, tout en local : aucune API LLM distante, aucun GPU loué.
- Python 3.12, Git avec `core.autocrlf=false` et `core.longpaths=true`.
- Fins de ligne : `* text=auto eol=lf` (voir `.gitattributes`).
- Réglages propres à une machine : dans `.env.local` (ignoré par Git, jamais versionné).

## Mise en place

Prérequis : Git, Python 3.12 (ou `uv`), et, pour les tests de conteneur plus tard, Podman.

Tout est dans le dossier du projet :

- Données lourdes (modèles, binaires llama.cpp, clones, caches, cas synthétiques, journaux, rapports) :
  `data\`, ignoré par Git. `AUTODEBUG_DATA_DIR` (`.env.local`) permet de les déplacer ailleurs ; vide ou absent = `data\`.
- Venv : `.venv\`, ignoré par Git. Ne pas la déplacer : un venv contient des chemins absolus.
- `.env.local` (copie de `.env.local.example`, ignoré par Git) : réglages propres à la machine.
- `UV_LINK_MODE=copy` (variable utilisateur) : à régler si `uv sync` signale une erreur de liens physiques.
  Sur ce poste, `uv` est lancé par `python -m uv`, car aucun binaire `uv` n'est dans le PATH.

```powershell
# 1. Vérifier la machine (ajouter -NoGpuExpected sur une machine sans GPU NVIDIA)
powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1 -NoGpuExpected

# 2. Créer l'environnement virtuel (.venv) et installer le projet avec ses outils de dev
uv sync --extra dev --extra eval

# 3. Vérifier le code et les tests
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Sans `uv` : `py -3.12 -m venv .venv`, puis `.venv\Scripts\pip install -e .[dev]`.

## Commandes

```powershell
uv run autodebug --version
uv run autodebug index  <chemin-du-depot>
uv run autodebug search <chemin-du-depot> "<requete>" -k 10
```

Interface graphique locale (http://127.0.0.1:8765, hors ligne) : `python -m uv run autodebug ui`
(`--dev` : guide de style). Voir `docs/ui.md`.

## Indexeur (J3)

`src/autodebug/indexer/` : symboles Python par tree-sitter (`symbols.py`), découpage des
identifiants snake/CamelCase (`tokens.py`), index `RepoIndex` (`repo_index.py`) avec recherche
BM25 (bm25s), graphe d'appels (networkx), cache par SHA-256 du contenu du fichier
(`data/cache/index/`). `dense.py` ne contient que l'interface : la recherche dense est reportée
au Legion (`DenseUnavailable` échoue explicitement).

Approximations connues : le graphe d'appels résout les noms par identifiant (même fichier en
priorité, sinon au plus 5 cibles) ; pas d'analyse de types ; les symboles au niveau module ne
sont pas indexés.

## Mesure de localisation (BM25 seul, niveau fichier)

`uv run python -m eval.localize_bm25 --out v2` (résultats dans `eval/results/`).

| Version | Acc@1 | Acc@5 | MRR | Tâches mesurées | Statut |
|---|---|---|---|---|---|
| **v1** — symboles seulement | 0,5789 | 0,7895 | 0,6726 | 19 / 20 | **défaut** |
| v2 — + pseudo-symbole module (tous fichiers) | 0,4737 | 0,7368 | 0,5874 | 19 / 20 | rejetée |
| v3 — module seulement si fichier sans autre symbole | 0,5263 | 0,7368 | 0,6106 | 19 / 20 | option `--module-fallback` |
| **v4** — v1 + tests exclus du corpus BM25 | **0,5789** | **0,8421** | **0,6788** | 19 / 20 | **défaut de la localisation** (`--exclude-tests`) |

**Ce qu'on en retient :** le pseudo-symbole module ne fait pas mieux que l'absence de symbole module,
même limité aux fichiers sans autre symbole : v3 reste sous v1, donc v1 n'est pas remplacée par v3 ;
v3 reste une option (`--module-fallback`). Exclure les tests du corpus BM25 (v4) est ≥ v1 sur les trois
métriques : c'est le défaut de la localisation, mais l'écart est mince (un passage de rang vers le top 5 sur 19
tâches). La recherche générale de la CLI garde les tests (`search` sans `--exclude-tests`), car l'agent en a besoin.

**Non mesurée : `NREL/hescore-hpxml` (1 tâche).** Le dépôt est introuvable sur GitHub
(« Repository not found »). Elle est exclue des deux mesures, consignée dans le champ
`non_mesurees` des JSON. Acceptée à 19/20 par le chef de projet. La v2 régresse : voir
`docs/avancement.md`, section 3.

## Démo hors ligne

```powershell
uv run python -m scripts.prepare_demo                      # une fois, avec réseau
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1  # hors ligne, moins de 2 minutes
```

Détails, ensembles et reports : `docs/avancement.md`.

## Structure

La racine du dépôt est le dossier `Debugging-System` lui-même.

```
Debugging-System/
├── pyproject.toml   .gitattributes   .gitignore   README.md   .env.local.example
├── scripts/
│   ├── check_env.ps1          # vérifie la machine (Windows natif)
│   └── llama-server.ps1       # (T2, plus tard) lance le LLM local
├── docker/generic-python.Dockerfile   # (T4, plus tard)
├── src/autodebug/
│   ├── config.py  llm.py  sandbox.py  graph.py  report.py  cli.py     # (plus tard)
│   ├── indexer/  repro/  localize/  explain/  repair/                   # (plus tard)
│   └── baseline_explain.py                                              # (plus tard)
├── prompts/                   # (T3) un fichier .md par nœud, versionné
├── eval/
│   ├── inventory.py           # inventaire SWE-rebench + SWE-bench-Live, ensembles figés  (J2)
│   ├── localize_bm25.py       # (J3) Acc@1 / Acc@5 / MRR, BM25 seul
│   ├── run_benchmark.py  metrics.py  stats.py  mine_pairs.py            # (plus tard)
│   └── sets/                  # tuning.txt, compare.txt, ablation.txt, final.txt, inventory_report.json
├── training/                  # (T7 / plus tard) build_repro_targets.py, train_retriever.py, train_lora_2b.py
├── tests/                     # pytest (marqueur `gpu` pour ce qui exige le GPU)
├── data/                      # ignoré par Git ; remplacé par AUTODEBUG_DATA_DIR si réglé (.env.local)
└── docs/avancement.md         # (J4) note d'avancement
```

Marqueur `gpu` : les tests qui exigent le GPU et le serveur LLM sont marqués et ne tournent
pas sur la machine temporaire (`uv run pytest -m "not gpu"`).

## Inventaire des tâches (J2)

Métadonnées seulement, aucune image Docker. Sources épinglées par révision :
`nebius/SWE-rebench` (`89cdfbab…`), `SWE-bench-Live/SWE-bench-Live` (`babb27e4…`) et
`nebius/SWE-rebench-leaderboard` (`34d5a588…`, splits mensuels 2025_01 à 2026_03, ajoutée en J2
après coup ; le split `test` n'est pas utilisé).

Fenêtres (sur `created_at`), ensembles disjoints, graine `42` :

| Fichier | Taille | Fenêtre | Ordre de tirage |
|---|---|---|---|
| `tuning.txt` | 20 | < 2026-03-02 | figé en J2 (hash épinglé, inchangé) |
| `final.txt` | 80 | >= 2026-03-02 | 1er |
| `compare.txt` | 20 | reste >= 2026-03-02, complété par janvier–février 2026 | 2e |
| `ablation.txt` | 60 | 2025-10-01 → 2026-03-01 inclus | 3e |

**Justification de l'ablation (fenêtre 2025-10-01 → 2026-03-01).** L'ablation compare des
variantes de l'agent avec le même modèle : une contamination éventuelle touche toutes les
variantes de la même façon. Cet ensemble ne sert donc jamais à publier un chiffre absolu.

```powershell
uv sync --extra eval
uv run python -m eval.inventory      # télécharge data/raw/ (~125 Mo), écrit eval/sets/
uv run pytest tests/test_inventory.py
```

Règles : tâche Python = patch modifiant un `.py` ; URL de PR connue ; `FAIL_TO_PASS` non vide ;
champ `docker_image` renseigné (présence seulement, l'existence sur le registre n'est pas vérifiée) ;
dédoublonnage par URL de PR ; tirage à graine `42`.

## Licence

MIT (proposée, à confirmer par le chef de projet).
