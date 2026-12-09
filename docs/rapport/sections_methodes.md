# Sections méthode du rapport — brouillons sans résultat du `final`

> Brouillons rédigés à partir des documents déjà présents dans le dépôt (`docs/*.md`, `README.md`,
> `eval/`, `prompts/`). Ce fichier ne contient que la méthode ; les résultats mesurés sont dans
> `docs/rapport/rapport.md` (sections 5 à 8) et dans les fichiers sources cités. Tout chiffre
> ci-dessous est copié d'une source datée et citée ; ce qui n'est pas mesuré est écrit
> « non mesuré ».

---

## 1. Architecture du système

### 1.1 Pipeline LangGraph

Le graphe est `ingest_issue → index_repo → reproduce → localize → explain → generate_patches →
validate → select → report` (`docs/REPRISE.md`, § 1 ; `docs/rapport/rapport.md`, § 3.1). Le code
correspondant est `src/autodebug/graph.py` et `src/autodebug/pipeline.py`.

| Étape | Rôle | Source |
|---|---|---|
| Ingestion | issue + spécification de tâche ; vue agent sans fuite | `docs/rapport/rapport.md`, § 3.1 |
| Indexation | symboles Python, recherche BM25, graphe d'appels, cache | `README.md`, § « Indexeur (J3) » |
| Reproduction | un test pytest validé par le critère v2 | `prompts/reproduce.md`, `docs/rapport/rapport.md`, § 3.1 |
| Localisation | fusion RRF : BM25 + pile d'appels + SBFL Ochiai | `docs/REPRISE.md`, § 1 |
| Explication | cause racine (symbole, fichier, mécanisme), juge v2 | `docs/rapport/rapport.md`, § 3.1 |
| Patch | éditions SEARCH/REPLACE minimales, validées | `prompts/generate_patches.md`, `docs/rapport/rapport.md`, § 3.1 |
| Exécution isolée | bac à sable local ou Podman, `reset`, réseau coupé | `docs/t4_podman.md`, `docs/e1_harnais.md` |
| Évaluation | harnais SWE, résolu strict / ajusté, checkpoints | `eval/swe_harness.py`, `docs/e1_harnais.md` |

Anti-fuite : l'agent ne reçoit que `instance_id`, `repo`, `base_commit`, `problem_statement` et
`docker_image`. Les champs `patch`, `test_patch`, `FAIL_TO_PASS` et `PASS_TO_PASS` (et variantes)
sont réservés au harnais (`docs/REPRISE.md`, § 3 ; `src/autodebug/task_spec.py::agent_view`, cité par
`docs/rapport/rapport.md`, § 1, ligne 39). Les étiquettes de sous-groupes ne sont jamais injectées
dans le contexte de l'agent (`docs/analyse_prevue.md`, § 2, point 6 ; `docs/rapport/rapport.md`,
§ 4.4).

### 1.2 Indexeur tree-sitter + BM25

`src/autodebug/indexer/` extrait les symboles Python avec tree-sitter (`symbols.py`), découpe les
identifiants snake_case / CamelCase (`tokens.py`), construit `RepoIndex` (`repo_index.py`) avec
recherche BM25 (`bm25s`) et graphe d'appels (`networkx`). Le cache est indexé par SHA-256 du contenu
de chaque fichier, dans `data/cache/index/` (`README.md`, § « Indexeur (J3) » ;
`docs/rapport/rapport.md`, § 3.1). `dense.py` ne fournit que l'interface : la recherche dense est
reportée et échoue explicitement par `DenseUnavailable` (`README.md`, même section).

Limites connues et documentées : résolution des appels par identifiant (même fichier en priorité,
sinon au plus 5 cibles), absence d'analyse de types, symboles de niveau module non indexés par
défaut (`README.md`, même section ; `docs/rapport/rapport.md`, § 3.1).

### 1.3 Localisation RRF

La localisation combine trois signaux par fusion **RRF** : BM25, la pile d'appels issue du test de
reproduction et le **SBFL Ochiai** (`docs/REPRISE.md`, § 1 ; `docs/rapport/rapport.md`, § 3.1).
La variante **v4**, défaut de la localisation, exclut les tests du **corps du corpus BM25** — et non
du classement après coup, car l'IDF et la normalisation de longueur en dépendent
(`docs/avancement.md`, § 3, méthode v4). La recherche générale de la CLI garde les tests, dont
l'agent a besoin pour la reproduction (`docs/rapport/rapport.md`, § 3.1). L'interrupteur
`AUTODEBUG_LOC=bm25` désactive pile et SBFL pour l'ablation BM25 seule
(`docs/rapport/rapport.md`, § 4.3).

Les métriques de localisation sont Acc@1, Acc@5 et MRR au niveau fichier, le rang d'un fichier
étant le meilleur rang de ses symboles (`docs/rapport/rapport.md`, § 4.2). Valeurs mesurées : voir
le rapport assemblé, § 5.1 (399 paires) et § 6.1 (final).

### 1.4 Patchs SEARCH/REPLACE et validation

Le nœud `generate_patches` demande une ou deux éditions minimales ; chaque édition est un couple
`search` / `replace`, où `search` est un extrait **exact** du fichier (espaces et indentation
compris) apparaissant **une seule fois**, et où `replace` le remplace. Le prompt interdit d'ajouter
des tests, de modifier des fichiers de test et de toucher à des fichiers hors contexte
(`prompts/generate_patches.md`, lignes 3 à 12).

La validation rejoue le test de reproduction et les tests existants de non-régression ; un patch
retenu sans reproduction valide est marqué « NON VÉRIFIÉ par reproduction »
(`docs/REPRISE.md`, § 1 ; `docs/avancement.md`, § 10, ligne 269 « Correctif de rapport »). Le
harnais applique
ensuite le `test_patch` et lit les statuts pytest dans le résumé `-rA`
(`docs/e1_harnais.md`, § « Règle »). Résultats de validation des patchs : voir le rapport assemblé,
§ 5.2 et § 6.1.

---

## 2. Environnement

### 2.1 Poste et contraintes

Machine Lenovo Legion 5 : i7-13650HX, 16 Go de RAM, RTX 5050 Laptop 8 Go, Windows 11 natif,
pilote NVIDIA 621.24 (`docs/REPRISE.md`, § 2). Le rapport donne 15,7 Go de RAM utilisables et la
même GPU (`docs/rapport/rapport.md`, § 3.2). Aucune distribution WSL, aucune API LLM distante, aucun
GPU loué, open source uniquement (`README.md`, § « Contraintes » ; `docs/REPRISE.md`, § 3). Les
fins de ligne sont LF (`README.md`, § « Contraintes ») ; les réglages machine vivent dans
`.env.local`, ignoré par Git. Les données lourdes (modèles, binaires llama.cpp, clones, caches,
journaux) vivent dans `data/`, également ignoré, avec relocalisation possible par
`AUTODEBUG_DATA_DIR` (`README.md`, § « Mise en place »).

`uv` est appelé par `python -m uv`, avec `UV_LINK_MODE=copy`, et l'installation est
`python -m uv sync --extra dev --extra eval --extra sandbox --extra baseline`
(`docs/REPRISE.md`, § 2). Aucune modification de `pyproject.toml` ni de `uv.lock` n'est prévue
dans ces sections méthode.

### 2.2 llama.cpp et modèle

Le serveur local est llama.cpp (binaire Windows CUDA 13.5 dans `data/tools/llama-cpp/`) avec
**Qwen3.5-9B Q4_K_M** dans `data/llm/`, servi sur `http://127.0.0.1:8080` par
`powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b [-Ctx 16384]`
(`docs/REPRISE.md`, § 2). Le modèle 35B-A3B est écarté sur cette machine pour cause de RAM
insuffisante (`docs/REPRISE.md`, § 2 ; `docs/rapport/rapport.md`, § 3.2). La configuration figée de
l'agent est `secours,fenetres` (`docs/gel_agent.json`). Les réglages mesurés par `llama-bench` sont
consignés dans `docs/rapport/rapport.md`, § 3.2 ; ils ne sont pas reproduits ici, ce brouillon ne
faisant pas de mesure.

### 2.3 Podman

Podman Desktop sert les images Linux de test ; la machine `podman-machine-default` est en mode
**rootful**, nécessaire au `mem_limit`, et le SDK docker passe par
`npipe:////./pipe/docker_engine` (`docs/REPRISE.md`, § 2). Le bac à sable expose les mêmes
méthodes que le bac local (`run`, `write`, `read`, `apply`, `reset(keep)`, `close`) ; le dépôt est
dans `/testbed`, le réseau est coupé après installation et chaque usage repasse par `reset`
(`docs/t4_podman.md`, « Critère et résultat » ; `docs/REPRISE.md`, § 2). Le passage en rootful a
été nécessaire parce que le contrôleur `memory` n'était pas délégué en rootless
(`docs/t4_podman.md`, « Problèmes rencontrés et corrigés »). Le contrôle de l'environnement
(HEAD = `base_commit`, DNS coupé, reset propre) est décrit dans `docs/t4_podman.md`,
« Critère et résultat ». Les résultats de ce contrôle : voir le rapport assemblé, § 5.2.

---

## 3. Données et ensembles figés

### 3.1 Sources

Les sources déclarées sont SWE-rebench (splits `filtered` et `test`), SWE-bench-Live,
SWE-rebench-leaderboard et les 400 paires minées `eval/sets/mined_pairs.jsonl`
(`docs/rapport/rapport.md`, § 2.1). Le split `test` n'est pas branché dans `eval/inventory.py`,
qui garde `filtered` (`docs/F2_notes.md`, § 1). Le rapport signale 6 542 lignes dans `filtered`,
6 518 tâches éligibles dans `test` après les mêmes filtres et 14 748 lignes sans `docker_image`
(`docs/rapport/rapport.md`, § 2.3). La qualité des données et ses limites sont détaillées dans
`docs/F2_notes.md`, § 1 et § 5.

### 3.2 Ensembles figés et empreintes

Aucun ensemble de `eval/sets/` n'est modifié. Les six premiers SHA-256 sont ceux de
`docs/REPRISE.md`, § 3 (vérifiés le 22 novembre 2026) ; `dev_easy` vient de `docs/F2_notes.md`,
§ 2 ; `mined_pairs` de `docs/F2_notes.md`, § 5.4.

| Fichier | Taille | Rôle | SHA-256 complet | Source |
|---|---:|---|---|---|
| `eval/sets/tuning.txt` | 20 | développement et réglage | `8f69332b84f3c36f0fc8c9de732aa0cbe3a61fd8bd5559b4734d88a71fef5dee` | `docs/REPRISE.md`, § 3 |
| `eval/sets/final.txt` | 80 | évaluation finale A1 / A0 | `69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4` | `docs/REPRISE.md`, § 3 |
| `eval/sets/compare.txt` | 20 | comparaison externe | `4f5b748ec7de83f73d25019d4f1f5df31bd40e8eeaf74ca9c472eddb3e43f948` | `docs/REPRISE.md`, § 3 |
| `eval/sets/ablation.txt` | 60 | ablation (30 premières tâches utilisées depuis le 25/11) | `5e42ac9286fbf175f1adfe7c7f28c68deb9aff0697752e80e676f0777406f9fb` | `docs/REPRISE.md`, § 3 ; `docs/rapport/rapport.md`, § 4.3 |
| `eval/sets/loc200.txt` | 200 | localisation à grande échelle | `ceee797dbbc8e45562baeed4702cb216526c7a014a1e8fa9a33480fe0d3d4aba` | `docs/REPRISE.md`, § 3 |
| `eval/sets/synth60.txt` | 15 | pilote synthétique (boltons) | `bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e` | `docs/REPRISE.md`, § 3 |
| `eval/sets/dev_easy.txt` | 40 | vraies tâches faciles, développement | `034b01463c1a002afc791969dec91b76c49a9ade382b2721abe32cde69b0c293` | `docs/F2_notes.md`, § 2 |
| `eval/sets/mined_pairs.jsonl` | 400 | paires issue → correction | `acfaa08f187fbb5f5280394421c42fea09a5726b68a4b2e6088d4d24145f23b9` | `docs/F2_notes.md`, § 5.4 |

L'empreinte de `mined_pairs.jsonl` est aussi vérifiée par `eval/loc_pairs.py --check`
(`docs/rapport/rapport.md`, § 2.2). La validité de `dev_easy` a été revue après correction du
harnais : 39 tâches valides sur 40, la dernière étant exclue parce que son `FAIL_TO_PASS` passe
sans patch (`docs/REPRISE.md`, résumé du matin ; `docs/e1_harnais.md`, § « Validation »).
`dev_easy_v2` n'a pas été construit et `dev_easy` reste figé (`docs/rapport/rapport.md`, § 2.3).

---

## 4. Protocole d'évaluation

### 4.1 Harnais, « résolu » et validité

Le harnais (`eval/swe_harness.py`, `docs/e1_harnais.md`) applique le patch de l'agent, puis le
`test_patch`, et exige que tous les `FAIL_TO_PASS` passent et que tous les `PASS_TO_PASS` restent
verts. Deux règles sont publiées quand elles diffèrent : **stricte** (tous les P2P passent) et
**ajustée** (les P2P déjà en échec avec le code d'origine sont neutralisés). Une tâche dont
l'environnement est invalide — référence non résolue ou patch vide qui résout — est exclue du
dénominateur et comptée à part (`docs/e1_harnais.md`, § « Règle » ;
`docs/rapport/rapport.md`, § 4.1). Les tâches non lancées, interrompues ou sans checkpoint sont
« non mesurées », jamais des échecs ; aucune imputation n'est faite
(`docs/rapport/rapport.md`, § 4.1).

Le déroulé par tâche est : pull de l'image, A1 (configuration gelée), A0, harnais strict et ajusté,
puis suppression de l'image (`docs/REPRISE.md`, « ÉVALUATION FINALE », ligne 187). Les checkpoints
JSONL permettent la reprise après coupure (`docs/rapport/rapport.md`, § 4.2).

### 4.2 A1 contre A0

« A1 » est le pipeline LangGraph décrit à la section 1. « A0 » est la baseline
**mini-swe-agent 2.4.6 (MIT)**, avec le même modèle, dans le même conteneur de tâche
(`docs/REPRISE.md`, § 1 et § 4, ligne E3). La comparaison prévue sur `final` porte sur 80 tâches,
appariées par tâche, avec le même test statistique que l'ablation ; le taux A0 est la référence,
pas un plancher (`docs/analyse_prevue.md`, § 3.4). Aucune comparaison entre `final` et `ablation`
n'est prévue, et aucun chiffre absolu issu de l'ablation n'est publié
(`docs/analyse_prevue.md`, § 3.4). Résultats de la comparaison : voir le rapport assemblé, § 6.1.

### 4.3 Statistiques

La métrique principale est le **taux résolu**, avec intervalle de confiance 95 % de Wilson par
ensemble (`docs/analyse_prevue.md`, § 3.1 ; `docs/rapport/rapport.md`, § 4.1). Les comparaisons
appariées utilisent le **test de McNemar bilatéral** sur les paires résolu / non résolu ; à défaut
d'appariement, la différence de proportions est donnée avec son IC 95 %
(`docs/analyse_prevue.md`, § 3.4). Les métriques secondaires sont la reproduction (critère v2), la
localisation (Acc@1, Acc@5, MRR) et l'explication jugée v2 ; le coût et le temps sont tertiaires et
ne servent pas à classer les variantes (`docs/analyse_prevue.md`, § 3.2). Les sous-groupes de moins
de 10 tâches restent descriptifs et mentionnés « non concluant » (`docs/analyse_prevue.md`, § 3.4).

Le protocole T3' décrit dans `docs/rapport/t3_section.md` suit les mêmes règles pour la
reproduction seule : Wilson, McNemar exact et règle de succès arrêtée avant mesure. Résultats :
voir le rapport assemblé, § 7.

### 4.4 Pré-enregistrement

Le plan `docs/analyse_prevue.md` a été écrit le **23 novembre 2026**, avant l'ouverture des
résultats de `final` et `ablation`, et fixe à l'avance métrique principale, métriques secondaires,
sous-groupes, comparaisons, règle des petits effectifs et gestion des données manquantes
(`docs/rapport/rapport.md`, § 4.3). Le tag `gel-agent` a été confirmé avant l'étiquetage, et les
prompts et fichiers gelés sont empreintés dans `docs/gel_agent.json`
(`docs/rapport/rapport.md`, § 4.4). L'écart documenté au plan — passe manuelle déterministe à la
place des deux passes LLM pour l'étiquetage — est rapporté sans inventer d'accord inter-passes
(`docs/rapport/rapport.md`, § 4.4). Le protocole du fine-tuning T3' est pré-enregistré de la même
manière dans `docs/rapport/t3_section.md`, § 7.

---

## 5. Résultats

Les sections méthode ne contiennent aucun résultat d'exécution ; ceux-ci sont dans le rapport
assemblé :

- Architecture — validation des patchs et localisation : rapport § 5.1 et § 6.1.
- Environnement — contrôle Podman : rapport § 5.2.
- Données — contrôle des huit empreintes : rapport § 2.2.
- Protocole — taux résolus A1 / A0, IC Wilson, McNemar : rapport § 6.1.
- Protocole — métriques secondaires, croisements et sous-groupes : rapport § 6.1 et § 6.3.
- T3' — reproduction seule : rapport § 7 (et `docs/rapport/t3_section.md`).
- Explications — comparaison A/B : rapport § 8.5.
