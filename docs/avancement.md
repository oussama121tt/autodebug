# Avancement — semaine 1 (J1 à J4)

## 0. Machine (Legion) — état au 21 novembre 2026

Mesures faites sur cette machine après la mise à jour du pilote et le redémarrage. Le dépôt est dans `C:\Users\toumi\OneDrive\Bureau\autodebug` ; les données lourdes sont dans `C:\dev\autodebug-data` (`AUTODEBUG_DATA_DIR`, `.env.local`) et la venv dans `C:\dev\autodebug-venv` (`UV_PROJECT_ENVIRONMENT`), toutes deux hors de OneDrive.

| Élément | Valeur mesurée | Statut |
|---|---|---|
| Système | Windows 11 Famille (build 26100) | — |
| CPU | Intel Core i7-13650HX, 20 cœurs logiques | — |
| RAM | 15,7 Go | — |
| GPU | NVIDIA GeForce RTX 5050 Laptop, 8 Go VRAM ; Intel UHD | — |
| Pilote NVIDIA | 621.24 (Studio), CUDA 13.5 ; exigence ≥ 580 vue | OK |
| llama-server (b12599 CUDA 13.5) | `--list-devices` : CUDA0, RTX 5050 | OK |
| Qwen3.5-2B Q4_K_M, 100 % GPU (`-ngl 99`, `llama-bench`) | pp512 : 7 686 ± 642 t/s ; tg128 : 147,9 ± 2,0 t/s (2 répétitions) | mesuré |
| Python | 3.12.10 ; venv `C:\dev\autodebug-venv` (`uv sync --extra dev --extra eval`) | OK |
| Tests | ruff : OK ; pytest : 124 réussis, 1 ignoré (test d'intégration sans serveur) | OK |
| Git | 2.56.1 ; `core.longpaths=true`, `core.autocrlf=false` | OK |
| Chemins longs Windows | actifs | OK |
| Podman | 6.1.4, machine `podman-machine-default` (WSL) démarrée ; `quay.io/podman/hello` exécuté | OK |
| Disque C: | 364,7 Go libres (mesure finale de l'étape R) | OK |

Contrôle `scripts\check_env.ps1` (sans `-NoGpuExpected`), mesuré après le démarrage de Podman : 0 échec, 0 avertissement. Les résultats des sections 1 à 8 ci-dessous n'ont pas été modifiés.

État au 19 novembre 2026, machine temporaire (Windows 11 Pro, Intel i3-1115G4, 4 cœurs, 11,8 Go de RAM, GPU Intel UHD, **pas de NVIDIA**, Podman absent). Les chiffres ci-dessous sont **mesurés** sur cette machine ; ce qui ne l'a pas été est écrit « non mesuré ».

## 1. Ce qui marche

| Étape | Statut | Preuve |
|---|---|---|
| J1 — squelette, ruff, pytest, `check_env.ps1` | terminé | commit `c2afd9b` |
| J2 — inventaire et ensembles figés | terminé | commits `f78b453`, `7631fc1` |
| J3 — indexeur (tree-sitter, BM25, graphe d'appels, cache) + CLI | terminé | commit `d0b6610` |
| J3b — pseudo-symbole module (essai) | terminé, **régression mesurée** | commit `e2fe25c` |
| J3c — défaut revenu à v1, variante v3 en option, démo vérifiée | terminé | commit `86c603d` |
| J3d — exclusion des tests (v4) : défaut de la localisation, démo mise à jour | terminé | commit indiqué dans le résumé |
| J4 — démo hors ligne et note d'avancement | terminé | `scripts/demo.ps1`, ce document |

Tests : **31 passés / 31** (`uv run pytest`). Lint et format propres (`ruff`).

## 2. Ensembles de tâches (figés, graine 42, disjoints deux à deux)

Source : SWE-rebench (`nebius/SWE-rebench`), SWE-bench-Live (`SWE-bench-Live/SWE-bench-Live`) et SWE-rebench-leaderboard (`nebius/SWE-rebench-leaderboard`, splits 2025_01 à 2026_03). Mêmes filtres pour toutes : patch qui modifie un `.py`, URL de PR connue, `FAIL_TO_PASS` non vide, champ `docker_image` présent (présence seulement : l'existence sur le registre n'est pas vérifiée). Dédoublonnage par URL de PR.

Pool éligible : **8 788 tâches**.

| Fichier | Taille | Fenêtre (`created_at`) | Disponibles après filtres | Pris | Hash SHA-256 |
|---|---|---|---|---|---|
| `tuning.txt` | 20 | < 2026-03-02 | 8 702 (pool < mars 2026, mois entiers) | 20 | `8f69332b84f3c36f0fc8c9de732aa0cbe3a61fd8bd5559b4734d88a71fef5dee` |
| `final.txt` | 80 | ≥ 2026-03-02 | 85 | 80 | `69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4` |
| `compare.txt` | 20 | reste ≥ 2026-03-02 (5), complété par janvier–février 2026 (15) | 5 + 94 | 5 + 15 | `4f5b748ec7de83f73d25019d4f1f5df31bd40e8eeaf74ca9c472eddb3e43f948` |
| `ablation.txt` | 60 | 2025-10-01 → 2026-03-01 inclus | 225 (après `final` et `compare`) | 60 | `5e42ac9286fbf175f1adfe7c7f28c68deb9aff0697752e80e676f0777406f9fb` |

Ordre de tirage : `final` → `compare` → `ablation`. Le hash de `tuning.txt` est celui du J2, vérifié inchangé à chaque étape. Détail complet : `eval/sets/inventory_report.json`.

**Justification de l'ablation.** L'ablation compare des variantes de l'agent avec le même modèle : une contamination éventuelle touche toutes les variantes de la même façon. Cet ensemble ne sert donc jamais à publier un chiffre absolu.

**Interdit avant la semaine 6** : aucune exécution sur `final.txt`. Rien n'a été lancé dessus.

### Changement de frontière (16 avril → 2 mars 2026)

Le plan initial réservait `compare`, `ablation` et `final` aux tâches créées après le 16 avril 2026. Dans les sources, **aucune tâche** ne satisfait cette condition : la plus récente de SWE-rebench v1, SWE-bench-Live, SWE-rebench-V2.1, SWE-rebench-V2 et SWE-rebench-V2-PRs date d'octobre 2025 au plus tard, et le leaderboard s'arrête à mars 2026. La règle a été changée par décision du chef de projet : `final` part du 2 mars 2026 (85 tâches disponibles, seuil 80), la frontière de `tuning` reste à la date d'origine (< 2 mars 2026). `ablation` devient une fenêtre à part (2025-10-01 → 2026-03-01).

### Recherche de tâches plus récentes (Harbor Hub)

Recherche web (extraits seulement, pages non ouvertes) sur `swe-rebench/swe-rebench-leaderboard` : 860 tâches annoncées, soit le même effectif que le split Hugging Face du leaderboard. Aucune tâche postérieure à mars 2026 n'apparaît dans les extraits. Rien n'a été intégré.

## 3. Localisation fichier, BM25 seul — avant / après

Méthode : requête = texte complet de l'issue ; cible = fichiers `.py` non-test modifiés par le patch de référence ; dépôts clonés en mode léger (`blob:none`), un par un, supprimés après usage. Mesure sur `tuning.txt`.

| Version | Acc@1 | Acc@5 | MRR | Tâches mesurées | Statut |
|---|---|---|---|---|---|
| **v1** — symboles seulement | **0,5789** (11/19) | **0,7895** (15/19) | **0,6726** | 19 / 20 | **défaut** |
| v2 — + pseudo-symbole module (tous fichiers) | 0,4737 (9/19) | 0,7368 (14/19) | 0,5874 | 19 / 20 | rejetée |
| v3 — module seulement si fichier sans autre symbole (`--module-fallback`) | 0,5263 (10/19) | 0,7368 (14/19) | 0,6106 | 19 / 20 | option documentée |
| **v4** — v1 + tests exclus du corpus BM25 (`--exclude-tests`) | **0,5789** (11/19) | **0,8421** (16/19) | **0,6788** | 19 / 20 | **défaut de la localisation** |

**Résultat v4 (J3d).** Tableau v1 / v3 / v4 : v4 est ≥ v1 sur les trois métriques (Acc@1 égal, Acc@5 +0,05, MRR +0,006), donc elle devient le défaut de la localisation, selon la règle fixée. L'écart est **mince** : un seul passage de rang vers le top 5 (`conan-17387`, 6 → 4). Reculs : `conan-16870` (14 → 21), `sqllineage-550` (1 → 2), `datalad-next-134` (8 → 10), `construct-1040` (1 → 3). Améliorations : `haystack-7681` (2 → 1), `xsdata-902` (4 → 1), `conan-17387` (6 → 4). Sur 19 tâches, cela ne permet pas de conclure à une amélioration significative.

**Méthode v4.** L'exclusion se fait *dans le corpus* BM25, pas après le classement. Un simple filtrage post-classement donnerait exactement v1, puisque v1 excluait déjà les tests du classement des fichiers : l'IDF et la normalisation de longueur changent avec le corpus. Le défaut de `search` (CLI) garde les tests, car l'agent en a besoin pour la reproduction ; le défaut de la mesure exclut les tests (`--keep-tests` pour revenir à v1/v3).

**Limite de la règle « fichier de test ».** `dummyserver/hypercornserver.py` (serveur de test d'urllib3, hors dossier `tests/`) n'est pas exclu. La règle repose sur le chemin (`tests/`, `test`, `testing`, `test_*.py`, `*_test.py`, `conftest.py`).

**Ce qu'on en retient.** Le pseudo-symbole module, sous quelque forme que ce soit, ne fait pas mieux que l'absence de symbole module. En v2 il fait baisser les trois métriques ; en v3, où il ne concurrence jamais les fonctions et classes, il reste sous v1 sur les trois métriques. Selon la règle fixée par le chef de projet (v3 devient défaut seulement si ≥ v1 sur les trois métriques), **v1 reste le défaut**. v3 reste accessible par `--module-fallback`. Les tâches les plus touchées par v2 : `urllib3-3527`, `lstmcpipe-399`, `favicon-17`, `datalad-next-134`, `borgbackup-6683`, `pypsa-964`, `conan-16870`, `conan-17387` (8 reculs), une seule amélioration (`haystack-7681`). Le diagnostic (le code de niveau module, dense en identifiants, fait monter des fichiers comme `setup.py` ou `examples.py`) n'a pas été vérifié par une expérience dédiée.

Contrôle de reproductibilité : le défaut du code, relancé après J3c, donne les mêmes rangs que v1 sur les 19 tâches (comparaison tâche par tâche).

**Non mesuré** : `NREL/hescore-hpxml` (1 tâche, `hescore-hpxml-190`). Le dépôt n'est pas accessible sur GitHub (« Repository not found »). Elle est exclue des deux mesures et consignée dans le champ `non_mesurees` des deux JSON. Acceptée à 19/20 par le chef de projet.

Résultats bruts : `eval/results/localize_bm25_tuning_v1.json`, `localize_bm25_tuning_v2.json` et `localize_bm25_tuning_v3.json`. Reproduire : `uv run python -m eval.localize_bm25 --out <nom>` (v1 et défaut), `... --out v3 --module-fallback` (v3).

Temps (machine temporaire, i3) : indexation de 0,1 à 19,5 s par base de commit selon la taille du dépôt (conan : 8 à 20 s pour 981 fichiers ; urllib3 : 2,5 s pour 81 fichiers). Moyenne de 5,1 s par tâche en v1. Durée de la mesure v2 : 181 s, clones inclus.

## 3bis. Comparaison tuning (19 tâches) vs loc200 (199 tâches), variante v1

| Métrique | tuning, v1 (n = 19) | loc200, v1 (n = 199) | Écart | IC 95 % loc200 |
|---|---|---|---|---|
| Acc@1 | 0,5789 | 0,4271 | **−15,2 points** | [0,362 ; 0,498] |
| Acc@5 | 0,7895 | 0,7337 | −5,6 points | [0,673 ; 0,794] |
| MRR | 0,6726 | 0,5686 | −10,4 points | [0,515 ; 0,624] |

Variante v4 sur loc200 (défaut conservé) : Acc@1 0,4121, Acc@5 0,7437, MRR 0,5627 (IC 95 % dans `eval/results/localize_bm25_loc200_v4.json`).

**Conclusion.** Les chiffres sur 19 tâches étaient optimistes : l'écart atteint environ 15 points sur Acc@1, mais seulement 6 points sur Acc@5 et 10 sur MRR. Seuls les chiffres sur 199 tâches, avec intervalles de confiance, font foi. Les 19 tâches de `tuning.txt` ne servent qu'au réglage.

## 4. Démo (hors ligne)

- Préparation, une seule fois, avec réseau : `uv run python -m scripts.prepare_demo`. Clone complet de `urllib3` (pack Git de 10 Mo, 4 216 commits) positionné sur le commit de base de `urllib3-3527`, texte de l'issue, provenance. Rangé dans `data/demo/` (ignoré par Git).
- Rejeu, sans réseau : `powershell -ExecutionPolicy Bypass -File scripts\demo.ps1`.
- Mesures réelles : **5,3 s** à froid (cache vide), **2,6 s** à chaud (J4). Après J3c, comportement par défaut : **3,5 s** au total, 1 883 symboles (comme v1).
- Démo J3d (`search --exclude-tests`, comportement par défaut de la localisation v4) : 665 symboles, **3,2 s** au total. Top 10 : `_fp_read` de `response.py` en tête (rang 1), puis des fonctions et méthodes de `src/` et `dummyserver/`. **Aucun symbole module et aucun fichier du dossier `test/`.** `dummyserver/` n'est pas exclu par la règle de chemin (voir ci-dessus).
- Démo sans `--exclude-tests` : la recherche générale garde les tests (comportement voulu pour l'agent).
- Le rapport de J4 (rang 1 = `util/wait.py:module`) concernait la variante v2 et n'est plus le comportement par défaut.

## 5. Ce qui est reporté au Legion

Dépendant du GPU, du pilote CUDA ou de Podman, non réalisable sur la machine temporaire :

- **T2** — serveur LLM `llama-server.ps1`, mesures de vitesse (9B GPU, 35B-A3B avec `--n-cpu-moe`), tableau 4k / 32k.
- **T3 (intégration réelle)** — client LLM contre llama-server. La partie serveur simulé reste à faire (optionnelle, pas commencée).
- **T4** — bac à sable Podman (`sandbox.py`) et vérification FAIL_TO_PASS sur une tâche.
- **T6** — baseline mini-swe-agent sur `compare.txt` (20 × 2 modèles).
- **T7** — test de fumée LoRA Qwen3.5-2B.
- **Recherche dense** (embeddings Qwen3-Embedding-0.6B) — l'interface existe (`indexer/dense.py`), l'implémentation n'est pas faite.
- **Images Docker** — existence réelle sur le registre non vérifiée ; à faire avant T4.
- Re-mesure de la localisation avec le GPU et, si retenu, avec la version corrigée des pseudo-symboles module.

## 6. Problèmes ouverts et décisions en suspens

- **Pseudo-symbole module** : résolu par décision A. Le défaut est v1 (pas de symbole module dans le classement). La variante v3 (`--module-fallback`) est mesurée et sous v1 ; elle reste une option documentée. Pistes non testées : ne garder que la docstring et les noms importés ; pondérer le score du module.
- **Tests dans la recherche générale** : gardés par défaut (voulu pour l'agent) ; exclus seulement avec `--exclude-tests`.
- **Règle de test par chemin** : ne couvre pas `dummyserver/` ni les fichiers de test sans convention de nommage.
- **Écart de v4 sur 19 tâches** : un passage de rang vers le top 5 seulement ; à rejuger sur `compare.txt` (T6, Legion) avant de conclure.
- **Données démo hors Git** : `data/demo/` n'est pas versionné. Sur le Legion, relancer `prepare_demo` une fois (réseau requis).
- **Requête = texte complet** (décision du chef de projet) : les mots courants diluent BM25 sur les longues issues ; non testé.
- **Graphe d'appels approximatif** : résolution par nom (même fichier, sinon au plus 5 cibles), pas d'analyse de types.
- **Cache d'index** : toute modification de `symbols.py` doit vider `data/cache/index/` (pas de version de cache).
- **Espace disque** : 11,28 Go libres en fin de J4. Budget J2+J3 de 5 Go respecté (≈ 1,3 Go consommés).
- **Machine** : pas de NVIDIA, 11,8 Go de RAM, 4 cœurs. Le brief décrit une autre machine ; le Legion (demain 17 h) doit être vérifié avec `check_env.ps1` sans `-NoGpuExpected`.

## 7. Dépendances (licences)

`pyarrow` (Apache 2.0), `huggingface-hub` (Apache 2.0), `tree-sitter` (MIT), `tree-sitter-python` (MIT), `networkx` (BSD-3), `bm25s` (MIT), `numpy` (BSD-3). Outils de dev : `pytest` (MIT), `ruff` (MIT). Gestionnaire : `uv` (Apache 2.0 / MIT).

## 8. Pilote synthétique (L0 à L4) et démo (K7)

Détail complet dans [docs/synthetique.md](synthetique.md). Résumé :

- Gel : **N = 15 cas, tous boltons** (au lieu de 60 : le constructeur n'a pas accepté plus de mutants dans la fenêtre horaire). SHA-256 de `eval/sets/synth60.txt` : `bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e`.
- Vérification : 15/15 cas valides avec le classement final.
- L3 (passe retenue, contexte 8192) : 8 terminés, 7 timeouts (240 s), 0 erreur. Reproduction 4/8 [IC95 12 % ; 88 %]. Aucun patch validé, donc pas de taux de correction.
- L4 : Acc@5 pipeline 2/4, BM25 1/4 ; McNemar p = 1,0. Échantillon trop petit pour conclure.
- K7 : rejeu hors ligne vérifié (42 s, sans LLM). Démo en direct non rejouée.
- Limites : N = 15 sur un seul dépôt, intervalles très larges, timeouts CPU, pas de patch validé.

## 9. N2 et N3 : mesures GPU (21 novembre 2026)

Machine : RTX 5050 Laptop 8 Go, 16 Go de RAM, llama.cpp b12599 CUDA 13.5. Réglages communs : `--flash-attn on`, cache KV q8_0 (K et V), tout sur le GPU (`-ngl 99`) sauf réglage `-ncmoe` du 35B. Mesures `llama-bench` (1 répétition pour le balayage du 35B, 2 pour le 9B). La RAM libre minimale est relevée en parallèle, à 2 s d'intervalle.

**Téléchargements (`fetch_assets --groupe n2`, SHA-256 vérifiés)** : Qwen3.5-9B Q4_K_M (5,7 Go) et Qwen3.6-35B-A3B UD-IQ3_XXS (13,2 Go). Débit observé d'environ 3 Mo/s : 1 h 25 au total.

**Qwen3.5-9B Q4_K_M, entièrement sur le GPU**

| Contexte | Lecture (pp512) t/s | Génération (tg64) t/s | VRAM pic | RAM libre min |
|---|---|---|---|---|
| 4k (d4096) | 2 043,7 ± 26,0 | 55,7 ± 0,4 | 5 737 Mio | 3 684 Mo |
| 32k (d32768) | 1 599,3 ± 3,4 | 46,2 ± 1,7 | 6 241 Mio | 2 525 Mo |

**Qwen3.6-35B-A3B UD-IQ3_XXS, balayage de `-ncmoe`** (1 répétition)

| `-ncmoe` | Contexte | Lecture t/s | Génération t/s | VRAM pic | RAM libre min |
|---|---|---|---|---|---|
| 40 | 4k | 325,1 | 34,1 | 2 578 Mio | 540 Mo |
| 30 | 4k | 392,5 | 42,0 | 5 284 Mio | 351 Mo |
| 24 | 4k | 320,1 | 45,7 | 6 856 Mio | 471 Mo |
| 16 | 4k | 57,5 | 5,7 | 7 830 Mio | 379 Mo (run de 117 s, contre 30 s à 36 s) |
| 30 | 32k | 414,8 | 36,4 | 5 590 Mio | 399 Mo |
| 24 | 32k | 450,5 | 39,6 | 7 160 Mio | 331 Mo |

**Réglage retenu pour le 35B : `-ncmoe 24`** : meilleure génération aux deux contextes et meilleure lecture à 32k. Le 35B fait tourner la RAM à la limite (RAM libre de 330 à 540 Mo sur tous les essais) : c'est un résultat, pas un échec. Avec `-ncmoe 16`, la génération tombe à 5,7 t/s et la passe prend 4 fois plus de temps ; c'est cohérent avec du swap, mais le swap n'est pas prouvé (aucun compteur de défauts de page mesuré). Le 35B reste un candidat, pas le modèle de l'agent : le 9B est plus rapide et tient en mémoire. Réglages dans `scripts/llama-server.ps1`.

**ERRATUM (voir section 10)** : les tableaux toybugs ci-dessous utilisaient un oracle v1 ; ils sont remplacés par ceux de la section 10 (oracle v2). Le pilote synth60 de cette section reste valable.

**N3 : validation GPU avec le 9B**

- `tests/test_llm_integration.py` contre llama-server GPU (9B) : **réussi**. La suite complète donne 125 réussis.
- Toybugs, critères v2 (`eval/toybugs_eval.py`, sortie `eval/results/toybugs_eval_9b_gpu_v2.json`). La v1 du 2B CPU est conservée dans `toybugs_eval_2b_cpu_v1.json` ; son rejugement en v2 (sans LLM) est dans `toybugs_eval_2b_cpu_v2_rejuge.json`.

| Cas | 2B CPU, v1 | 2B CPU, v2 (rejugé) | 9B GPU, v2 |
|---|---|---|---|
| Reproduction | 2/3 | 2/3 | 2/3 |
| Rang 1 | 2/3 | 2/3 | 2/3 |
| Explication correcte | 2/3 | 1/3 | 3/3 |
| Patch retenu | 2/3 | 2/3 | 3/3 |
| Durée totale | 147 s | non rejugé | 44,5 s |
| « corrige vraiment (test caché) » | non mesuré | non mesuré | non mesuré |

Le banc toybugs ne contient **pas de test caché** (seulement `repo/` et `oracle/reference.patch`) : la mesure « corrige vraiment » n'est pas faite ici. Elle est prévue pour synth60, qui a des tests cachés. Le cas `bug_none_name` n'est pas reproduit par le 9B : le test échoue « sans assertion », ce que le critère v2 refuse. Le pipeline retient quand même un patch, qui n'est pas validé par la reproduction.

- Démo en direct `demo_e2e.ps1 -Case bug_units_kib` avec le 9B : statut `termine`, **24,6 s**, rapport écrit dans `C:\dev\autodebug-data\reports\bug_units_kib.md`.
- Pilote synth60 (15 cas) avec le 9B : **non réalisé**, bloqué (voir ci-dessous).

**Blocage : pilote synth60 et régénération**

Le dossier `C:\dev\autodebug-data\synth` porte une ACL héritée `Tout le monde : DENY (DC)` (suppression d'enfants interdite), posée hors du dépôt. Cela empêche de supprimer les anciens cas et les répertoires de travail sous `synth`. Conséquences :

- `eval.synth.materialize boltons` a échoué pendant la suppression de `boltons-001`. Ce cas a **perdu son fichier de test caché** (`oracle/hidden` est vide). Il doit être régénéré.
- `eval.synth.verify_cases boltons` ne peut pas démarrer : la suppression du répertoire de travail échoue.
- La venv `venv-boltons` a été recréée par materialize (avant l'échec).
- Le dossier `llm/` a le même DENY, mais la création de fichiers reste permise : le téléchargement a fonctionné.

Je n'ai pas retiré cette ACL : elle n'a pas été posée par le dépôt et elle protège peut-être les cas cachés. Il faut une décision avant de continuer.

## 10. Décision modèle, rapatriement, pilote synth60 (21 novembre 2026)

**Décision** : Qwen3.5-9B Q4_K_M est le modèle de l'agent. Le 35B-A3B est écarté sur cette machine : RAM
libre de 0,3 à 0,5 Go pendant les mesures, incompatible avec les conteneurs Podman, et lecture 5 fois plus
lente que le 9B (320 à 450 t/s, contre 1 600 à 2 000 t/s). À réévaluer seulement si la RAM passe à 32 Go.
Tableau N2 (section 9) : le 35B est gardé comme mesure, sans réglage pour l'agent.

**Correction de mon banc (toybugs)** : l'oracle de `eval/toybugs_eval.py` utilisait le critère v1
(`classify_repro`, « échec sur une AssertionError »), alors que le pipeline utilise le critère v2
(`classify_repro_v2`). Le « non reproduit » de `bug_none_name` (9B) venait de ce désaccord, pas du pipeline.
L'oracle utilise désormais le critère v2. Les toybugs ont été rejoués, 2B CPU et 9B GPU. Les anciens
tableaux de la section 9 sont remplacés par celui-ci.

**Toybugs, critères v2, oracle v2** (3 cas, `eval/results/toybugs_eval_2b_cpu_v2.json` et
`toybugs_eval_9b_gpu_v2.json`) :

| Mesure | 2B CPU | 9B GPU |
|---|---|---|
| Reproduction | 2/3 | 3/3 |
| Rang 1 | 2/3 | 2/3 |
| Explication correcte | 2/3 | 3/3 |
| Patch retenu, vérifié par reproduction | 2/3 | 3/3 |
| Patch NON VÉRIFIÉ | 0 | 0 |
| Durée totale | 863 s (dont 785 s pour `bug_none_name`, abandonné) | 75 s |
| « Corrige vraiment » (test caché) | non mesuré : pas de test caché dans les toybugs | idem |

Le run 2B archivé (`toybugs_eval_2b_cpu_v1.json`, oracle v1) donnait 2/3 de reproductions et une
explication correcte sur 2 cas. Il n'est plus la référence.

**Pilote synth60, 15 cas, mêmes réglages d'agent** (`max_tokens` 1500, température 0, timeout 600 s ;
seul le serveur change). Données : `eval/results/l3/` (2B CPU) et `eval/results/l3_9b_gpu/` (9B GPU).
Dénominateur : 15 cas. Un timeout compte comme non reproduit et sans patch.

| Mesure | 2B CPU | 9B GPU |
|---|---|---|
| Statuts | 8 ok, 7 timeout (240 s) | 15 ok |
| Reproduction | 4/15 = 27 % [IC95 7 ; 47 %] | 7/15 = 47 % [IC95 20 ; 73 %] |
| Acc@5 pipeline (cas reproduits) | 2/4 = 50 % [0 ; 100 %] | 1/7 = 14 % [0 ; 43 %] |
| Acc@5 BM25 (mêmes cas) | 1/4 = 25 % [0 ; 75 %] | 1/7 = 14 % [0 ; 43 %] |
| Patch retenu | 0/15 = 0 % [Wilson 0 ; 20 %] | 0/15 = 0 % [Wilson 0 ; 20 %] |
| Patch vérifié / NON VÉRIFIÉ | 0 / 0 | 0 / 0 |
| Correction réelle (tests cachés) | 0/15 [Wilson 0 ; 20 %] | 0/15 [Wilson 0 ; 20 %] |
| Durée médiane (cas ok) | 66,7 s | 9,8 s |

Lecture : aucune passe ne produit de patch qui passe la reproduction et la régression sur ces 15 mutants. Les
intervalles bootstrap sont dégénérés pour les zéros ; les intervalles Wilson sont donnés à la place. Les Acc@5
portent sur 4 et 7 cas : intervalles très larges.

Pour le 9B, le journal (`llm_journal.jsonl`) montre des sorties LLM bien formées (28 appels `generate_patches`,
tous valides au format). Le blocage est à la validation : sur `boltons-001`, les deux patchs de chaque tour
passent la régression mais échouent la reproduction (rejeu diagnostic, graphe : `generate_patches` ×2,
`validate` ×2, `abandon`). Le 9B abandonne donc plus vite (médiane 9,8 s) : c'est la boucle de validation qui
s'arrête, pas un plantage. Le 2B produit surtout des timeouts.

**Correctif de rapport** : `pipeline.statut_patch` marque tout patch retenu sans reproduction valide comme
« NON VÉRIFIÉ par reproduction ». Le champ `statut_patch` est dans le JSON de chaque cas, le rapport Markdown
l'affiche, et `report_l4` compte ces patchs à part (`patch_detail`). Le test `tests/test_statut_patch.py` le
couvre. Aucun cas du pilote ne déclenche le chemin « NON VÉRIFIÉ » (aucun patch retenu) : le compteur est à 0.

**Rapatriement** : données dans `autodebug\data\` (SAUF `synth`, supprimé puis régénéré : 15/15). Venv dans
`.venv\`, recréée. Variable `UV_PROJECT_ENVIRONMENT` supprimée. `C:\dev\autodebug-venv` supprimé. Hash des
actifs vérifiés après déplacement : llama.cpp, cudart, 2B, 9B, 35B présents et conformes ; embedding non
téléchargé (non requis). `data/` et `.venv/` ignorés par Git. `check_env.ps1` : 0 échec, 0 avertissement.
Ruff propre, 128 tests passent.

## 11. Diagnostic synth60 et bac à sable Podman (T4)

- **Diagnostic du 0/15** (sans appel LLM) : `docs/diagnostic_synth60.md`. Première cause : test de
  reproduction faux pour 10 cas, test qui ne détecte pas la mutation pour 4, localisation ratée pour 1.
  Aucun cas n'atteint l'évaluation du patch. Trois hypothèses de correction, non implémentées.
- **Bac à sable Podman** (`src/autodebug/sandbox_podman.py`, extra `sandbox`, SDK docker 7.2) : critère atteint
  sur construct-1040 et favicon-17 (échec avant patch, succès après, reset propre). Détails, temps de pull
  (trois séries), temps de conteneur et RAM hôte avec le 9B : `docs/t4_podman.md`.
- **Réglage Podman** : la machine est passée en rootful (`mem_limit` refusé en rootless). Réversible.
