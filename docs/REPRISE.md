# REPRISE — à lire en premier (état au 22 novembre 2026, après U1 de l'interface)

> Ce document se suffit à lui-même.
> **Git : branche à jour = `main` (= `e-programme`), poussée sur origin le 22/11/2026.** Détails : § 9.

## REPRISE DU 09/12/2026 (génération T3' relancée à 04:20)

- État trouvé : 22/39 tâches faites par modèle, rien n'a tourné depuis le 26/11. Disque C: 103 Go
  libres (168 le 26/11) : Docker Desktop (installé le 26/11 au soir, 19 Go) et Ollama (03/12,
  5,5 Go) sont apparus, sans lien avec le projet. Disque virtuel de Podman : 136 Go pour 9 Go de
  données.
- **Seuil disque** : 50 Go, une seule image à la fois, sans préchargement (décision utilisateur ;
  150 était une marge de sécurité). Écart dans `analyse_prevue.md` § 6 ; variable
  `T3_DISQUE_MIN_GO=50`. **Pas de compactage de Podman pendant le projet** : à la fin, par une
  méthode sans `--allow-unsafe`.
- **04:24, contrôle après l'annonce de fermeture de Docker Desktop et d'Ollama** : les deux
  **tournent encore** (`Docker Desktop.exe`, `com.docker.backend.exe`, `docker-agent.exe`,
  `ollama.exe`, `ollama app.exe` ; distribution WSL `docker-desktop` en marche). GPU : aucun
  processus, 0 Mio utilisés (llama-server pas encore lancé, image en téléchargement). RAM libre
  1 169 Mo ; `data/PAUSE_AUTRE_AGENT` déjà créé par la veille RAM. Non arrêtés par moi (pas à nous).
- **04:25, sur demande de l'utilisateur** : Docker Desktop et Ollama arrêtés par moi (`taskkill`,
  `wsl --terminate docker-desktop`). Après : aucun processus restant, `docker-desktop` arrêtée,
  aucun processus sur le GPU, RAM libre 2 073 Mo.
- **04:25-04:30** : 6 erreurs d'infrastructure (pipe `docker_engine` tenu par Docker Desktop, perdu
  à son arrêt) ; VM Podman redémarrée, lignes archivées et rejouées (écart dans
  `analyse_prevue.md` § 6).
- **~05:10, arrêt par Claude Code** : la génération et la veille RAM, lancées en tâches de fond de
  la session, ont été tuées par Claude Code (mémoire système critique, session inactive). État :
  **26/39 tâches complètes** pour les trois modèles, aucune ligne partielle, aucun processus
  restant (ni llama-server, ni Python, ni conteneur, ni image). La 27e tâche repart de zéro. RAM
  libre 2,1 Go à 05:14. Pas de relance sans accord de l'utilisateur (règle de Claude Code) ;
  conseillé : lancer la génération et la veille dans un terminal hors de Claude Code.
- Relance : veille RAM (`scripts.veille_ram`, journal `data/e4/veille_ram.log`) puis
  `T3_DISQUE_MIN_GO=50 python -u -m eval.t3_eval generer >> data/e4/t3_gen.log`.
- **06:52 et 06:53 : deux redémarrages par Windows Update** (KB5135565, KB5135566, KB5137299 ;
  User32 1074 TrustedInstaller « mise à jour (planifiée) », arrêts propres, aucun Kernel-Power 41
  ni 6008). Rien ne tournait (génération arrêtée depuis 05:10) : aucun fichier abîmé, 26/39 intact.
- **08:38, état des lieux validé par l'utilisateur** : Ollama (revenu au démarrage) arrêté ; fichier
  parasite `NUL` supprimé ; gel intact (aucune différence avec `gel-agent`) ; Podman tient
  `docker_engine` (Docker Desktop arrêté), port 8080 libre, RAM libre 7,3 Go, C: 99,7 Go.
- **08:41, relance détachée de Claude Code** (fenêtres à part, `Start-Process`) :
  - veille RAM : fenêtre `cmd` « veille_ram », journal `data/e4/veille_ram.log` ;
  - `scripts/chaine_t3.ps1` : génération (`T3_DISQUE_MIN_GO=50`) → contrôle (39 tâches par
    modèle, aucune erreur d'infrastructure, sinon arrêt avant le jugement) → `t3_eval juger` →
    `t3_stats`, arrêt à la première erreur. Journaux : `data/e4/chaine_t3.log` (étapes
    horodatées), `t3_gen.log`, `t3_juge.log`, `t3_stats.log`.
  - **11:23 : génération terminée**, 39/39 tâches pour les trois modèles, aucun doublon, aucune
    erreur d'infrastructure. 11:23:44 : jugement 9B lancé (journal `t3_juge.log`).
  - **11:25 : jugement 9B et `t3_stats` terminés**, chaîne sans erreur (aucun « juge
    indisponible », aucune erreur d'infrastructure). Statistiques copiées dans
    `eval/results/t3/t3_stats.{json,md}`. Sur 39 tâches communes : 2B base 6/39 (0,154,
    IC [0,073 ; 0,297]), 2B + LoRA 5/39 (0,128, IC [0,056 ; 0,267]), 9B 17/39 (0,436,
    IC [0,293 ; 0,590]) ; McNemar base/LoRA : 3 contre 2 discordantes, p = 1,0.
  - **Règle de succès écrite avant mesure** (2B + LoRA > 2B de base) : **non remplie, T3' est un
    échec** (5 < 6). Comparaison avec le 9B : descriptive.
  - Suite : explications de référence (9B) puis juge `gpt-oss-20b`, lancés de la même manière.
- **11:28, `scripts/chaine_explain.ps1` lancé** (fenêtre à part, `Start-Process`) : llama-server 9B
  → `eval.explain_eval.baseline_explain` (80 tâches du final, sortie
  `eval/results/baseline_explain/`) → contrôle (aucune erreur dans `etat.log`) → arrêt du 9B →
  `build_kit.py --set final` (graine 42, sortie `eval/results/explain/`) → llama-server
  gpt-oss-20b → `juge.py` → contrôle (toutes les paires notées) → `score.py` (notes du juge en
  `--csv`, sans annotations humaines) dans `eval/results/explain/score/`. Arrêt à la première
  erreur, serveur arrêté dans tous les cas. Journaux : `data/e4/chaine_explain.log` et un par
  étape (`baseline_explain.log`, `build_kit.log`, `juge_explain.log`, `score_explain.log`,
  `llama_9b_explain.log`, `llama_gptoss.log`). Relance : même commande que `chaine_t3.ps1` avec
  `scripts\chaine_explain.ps1` (chaque étape reprend où elle s'était arrêtée).
  - **Réglage du serveur du juge (infrastructure, choisi avant toute note)** : gpt-oss-20b (12 Go)
    ne tient pas en VRAM (8 Go) : `-ngl 99 -ncmoe 10` (experts de 10 couches sur le CPU),
    contexte 20 480, `-np 1`, autres options identiques à l'évaluation. Essai du 09/12 : chargé
    en 8 s, 7,6 Go de VRAM, invite de 6 263 tokens + 300 en sortie en 23 s. Prompt, température
    0, graine 42 et coupes du juge inchangés.
  - **11:46 : explications de référence terminées** : 79/80 faites, 1 ignorée
    (`azure-samples__azure-search-openai-demo-3025` : aucun candidat, ni A1 ni BM25), aucune
    erreur. Sorties versionnées dans `eval/results/baseline_explain/`. Kit A/B lancé à 11:46.
  - **11:46 : kit A/B** : 21 paires seulement (59 rapports A1 du final sans fiche RootCause,
    écartés par `build_kit.py` ; liste dans `manifeste.json`). Invites du juge après coupes :
    17 082 caractères au plus, dans le contexte de 20 480.
  - **12:05 : juge gpt-oss-20b et score terminés**, chaîne sans erreur : 21/21 paires notées
    (de 19 à 240 s par paire). Sorties dans `eval/results/explain/` (`notes_juge.*`,
    `score/score.{json,md}`). Pendant le juge, la RAM libre est descendue sous 1 Go : la veille a
    créé `data/PAUSE_AUTRE_AGENT` (fonctionnement prévu).
  - **`mapping.json` reste versionné** (reproductibilité ; décision de l'utilisateur). Vérifié le
    09/12 : `annoter.html` ne charge aucun fichier (ni `fetch`, ni script externe ; données
    intégrées, CSV produit en local avec les seules colonnes A/B) ; les paires (`A`, `B`,
    `candidats`, `ensemble`, `instance_id`, `issue`, `patch`), les 21 pages `taches/*.html`,
    `index.html` et `notes_juge.csv` ne contiennent ni le mapping ni le nom des sources (seule
    occurrence du mot « mapping » : le texte de l'issue de datamodel-code-generator-3070).
- **Après la file (09/12, demande de l'utilisateur)** :
  - `analyse_prevue.md` § 6 : écart « réglage du serveur du juge » et limite « explications sur
    21 tâches » ajoutés.
  - Analyse **exploratoire** de l'échec de T3' : `eval/results/t3/analyse_echec.md` (script
    `eval/t3_analyse_echec.py`, lecture seule). Principaux constats : réponses coupées à 1 500
    tokens et en boucle (première cause des deux 2B) ; le LoRA écrit des tests à fixtures
    absentes, motif présent dans 34 % des exemples d'entraînement ; un tiers des prompts des 2B
    dépasse 4 096 tokens ; 67 % de l'entraînement est synthétique (SWE-smith).
  - Deuxième annotateur des 21 paires = Claude (à l'aveugle, sauf une entrée du mapping vue
    plus tôt) : `notes_annotateur2_claude.csv` (`7f45d31`), score à deux annotateurs dans
    `eval/results/explain/score_2annot/`. Kappa pondéré juge/Claude : cause 0,31, emplacement
    0,60, preuves 0,19, clarté 0,20 ; préférence identique 13/21, aucun désaccord A contre B.
    Conclusion inchangée (préférence A1 / référence / égalité : 4 / 4 / 13 chez chacun).
  - **En attente** : « rapport PRÊT » de DeepSeek (`f-integration`), puis étape 5 : fusion de
    `f-integration`, ruff + tests, gel, démo, puis « PRÊT POUR MAIN ».
- **Reprise du rôle de DeepSeek (09/12, après-midi ; quota de DeepSeek épuisé jusqu'au 10/12 01:08)** :
  - `autodebug-donnees` : travail non commité de DeepSeek (rapport, diapos, figures) relu et commité
    sur `f-integration` (`50b8f59`, « travail DeepSeek non commité, quota atteint »).
  - Complément NLP exploratoire (pré-traitement, embeddings) sur `loc200` : `10d8543`,
    `eval/results/nlp_complement/rapport.md`.
  - Étape 5 : `origin/f-integration` fusionnée dans `f-agent` (`bb71b53`, aucun fichier gelé
    touché) ; `ruff format` sur 10 fichiers hors gel (`57dead1`) ; ruff propre ; **395 tests OK,
    1 sauté** (llama-server absent) ; gel vérifié (aucune différence avec `gel-agent`).
  - Rapport et diapos finalisés (`750a213`) : § 1.1 correspondance avec le cours, § 5.7
    pré-traitement et embeddings, § 7.8.2 pistes T3', § 8.5 accord humain « non mesuré »,
    § 10.0 fil rouge ; 20 diapositives ; figures régénérées sur les résultats réels ; plus aucune
    case « [À COMPLÉTER] ».
  - Démo plan A jouée une fois (13:10) : pipeline `bug_units_kib` **termine en 17,9 s**, patch
    vérifié. Les lanceurs `.exe` de uv sont bloqués par la stratégie de contrôle des applications
    de Windows : passer par `python -m …` (noté dans `docs/demo.md`). `autodebug-entree ui`
    plantait (`RecursionError`) : corrigé hors gel, test ajouté.
  - Lancer les tests : `python -m uv run python -m pytest -q` (pas `uv run pytest`, bloqué).
  - **Toute la file est terminée** (T3', explications de référence, juge). Reste ouvert : la
    veille RAM tourne encore dans sa fenêtre `cmd` (à fermer quand l'utilisateur le décide).
  - Si coupure : vérifier qu'aucun `t3_eval` ni `llama-server` ne tourne, puis relancer la même
    commande (`Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass',
    '-NoExit','-File','scripts\chaine_t3.ps1'`) ; chaque passe reprend par tâche.

## À LIRE EN PREMIER : arrêt du PC le 26/11 à ~11:55 et relance

**État exact**
- Génération T3' (`dev_easy`, 39 tâches) : **22 tâches terminées pour chacun des trois modèles**
  (2b, 2b-lora, 9b : 22 lignes chacun, aucune partielle, aucune erreur d'infrastructure restante).
- **Tâche à refaire depuis zéro** : la 23e, `nipreps__nibabies-351` (image en téléchargement à
  l'arrêt, rien d'enregistré). Restent 17 tâches.
- Données : `data/t3_eval/<modele>/generations.jsonl` (hors Git, **ne pas supprimer** `data/`).
- Téléchargements : poids 2B, juge `gpt-oss-20b` et les deux GGUF T3' complets. Aucune image Podman
  conservée : les pulls interrompus recommencent.
- Processus : tous arrêtés (génération, préchargement, llama-server, veille RAM, machine Podman).
  Les tâches de fond des deux sessions Claude sont finies : rien ne redémarre tout seul.

**Étapes restantes** : génération → jugement 9B → statistiques T3' → explications de référence →
juge `gpt-oss-20b`.

**Relance** (depuis la racine du dépôt, branche `f-agent`, Git Bash)
1. `git status -sb` ; `podman machine start`
2. Veille RAM (terminal à part) : `.venv/Scripts/python -m scripts.veille_ram`
3. `export PYTHONIOENCODING=utf-8`
   puis `.venv/Scripts/python -u -m eval.t3_eval generer >> data/e4/t3_gen.log 2>&1`
   (saute les 22 tâches faites ; llama-server lancé et arrêté par le script, port 8080 libre requis)
4. En parallèle (facultatif) : `.venv/Scripts/python -u -m scripts.prefetch_t3`
5. `.venv/Scripts/python -m eval.t3_eval juger` (reprend par tâche), puis
   `.venv/Scripts/python -m eval.t3_stats` ; copier les statistiques dans `eval/results/t3/`.
6. Explications : llama-server 9B sur 127.0.0.1:8080
   (`data/tools/llama-cpp/llama-server.exe -m data/llm/Qwen3.5-9B-Q4_K_M.gguf -c 32768 -ngl 99
   --flash-attn on -ctk q8_0 -ctv q8_0 --port 8080 --host 127.0.0.1`), puis
   `python -m eval.explain_eval.baseline_explain`, puis
   `build_kit.py --set final --baseline-dir eval/results/baseline_explain --out-dir <dir>`.
7. Juge : arrêter le 9B, servir `data/llm/gpt-oss-20b-MXFP4.gguf` sur 127.0.0.1 (12 Go :
   vérifier qu'il tient en RAM + VRAM, déchargement partiel ; RAM libre sous 1 Go : **réduire son
   contexte**), puis `eval/explain_eval/juge.py --paires <dir>/paires.jsonl --sortie <dir>` et
   `score.py` (`notes_juge.csv` passé en `--csv` sans annotations humaines). Prompt du juge figé.

Rappels : ne pas modifier l'agent ni relancer le final ; disque ≥ 150 Go (168 Go à l'arrêt) ; ne
rien fusionner dans `main` sans feu vert.

## RÉSUMÉ (26/11/2026, mis à jour à 01:55)

- **Harnais** (dev_easy, sans LLM) : 25/40 valides avant (37,5 % d'invalides) -> **39/40 après
  (2,5 %)**. Reste `tophat__syrupy-710` (le FAIL_TO_PASS passe sans patch). Leaderboard (format du
  final), 8 tâches hors ensembles figés : 8/8 valides au sens strict.
- **Trois défauts du harnais corrigés** avant le gel : installation (dépendances rejouées,
  isolation de build coupée) ; parseur pytest (un échec pouvait compter comme réussite) ; **le
  final et l'ablation n'étaient pas lisibles** (jeu leaderboard absent de `load_task`).
- **Choix** : `secours,fenetres`. Toutes les tâches communes (25) : désignent `+repro` (reproductions
  14 contre 13 ; résolu 1 et 1). Tâches en 32k dans les deux passes (12) : égalité (résolu 0 et 0 ;
  reproductions 7 et 7) -> `secours,fenetres`. Divergence -> `secours,fenetres`.
- **Gel** : tag `gel-agent` créé et poussé (commit `92875c4`, 07:59).
- **Final terminé** (26/11, 01:48) : **80/80**, toutes les exécutions en 32k ; 79 environnements
  valides, dont 73 au sens strict. `eval/results/final.md` et `final.json`.
  - Résolu : A1 0/73 (strict) et 0/79 (ajusté) ; A0 3/73 et 3/79 (4 %, Wilson 95 % : 1 ; 11 %) ;
    McNemar exact 3 / 0, p = 0,25.
  - A1 : reproduction 22/79 (28 %) ; Acc@5 fichier 58/79 contre 57/79 pour BM25 seul ; fonction
    37/79 contre 34/79. Premières causes d'échec : non reproduit 42, patch faux 16, test faux 15,
    localisation ratée 6.
- **Réserves à écrire avec ces chiffres** (constatées après le final, rien n'est changé) :
  - A0 : 41 exécutions sur 79 s'arrêtent sur `ContextWindowExceededError` (contexte fixé à 32k).
  - A1 : aucun patch sélectionné. 22 tâches reproduites, **88 candidats** (2 tours de 2, 62
    distincts). Correction du 26/11 : « 44 candidats » ne comptait que le dernier tour, seul gardé
    dans les enregistrements. Détail : `docs/diagnostic_final.md`.
- **Ablation arrêtée** le 26/11 à 01:55, 0 tâche terminée (écart dans `docs/analyse_prevue.md`
  § 6). Note fausse sur `conan-17387` retirée de `final.md`.
- **Nouveau plan** (chef de projet) : aucune modification de l'agent ni nouvelle exécution du
  final ; diagnostic exploratoire (`python -m eval.diagnostic_final extraire|rejouer|rapport`,
  reprise par tâche), puis T3', puis explications.
- **Incidents** : aucune erreur d'infrastructure ni reprise dans le final ; 1 environnement invalide
  (`azure-samples__azure-search-openai-demo-3025` : la suite télécharge un fichier `tiktoken`,
  impossible hors ligne) ; 6 tâches valides au sens ajusté seulement (`astronomy-commons__lsdb-1349`, `destine-climate-dt__aqua-2768`, `geopython__pygeoapi-2338`, `mempalace__mempalace-1004`, `pdm-project__pdm-3759`, `tox-dev__tox-3904`).
  Téléchargements : 2 coupures par le serveur (`curl` 56), reprises ; poids 2B (21:50) et juge
  gpt-oss-20b (01:20) complets, SHA-256 vérifiés. Avant le final : 04:56, llama-server relancé en
  16k pendant la passe 2 (ma suite de tests tournait en même temps : cause probable) ; 07:57, le
  rapport de mon essai a réécrit `eval/results/tuning_a0_a1.*` (restauré depuis Git).
- **RAM libre minimale** depuis le 25/11 05:17 : 107 Mo ; `data/PAUSE_AUTRE_AGENT` créé sous 1 Go
  et retiré au-dessus de 3 Go, 37 pauses. **Disque libre** : 167,5 Go à 01:51 (minimum 155,2 Go,
  au-dessus du seuil de 150).
- **Non comparables** : dev_easy (ancienne installation et ancien parseur) et le final.
- **Pilotage** : une seule session (celle ouverte le 25/11 après-midi). La file est arrêtée : ne
  pas la relancer. `veille_ram` tourne encore (tâche de fond de la session d'origine).

## Assouplissement du 26/11 : T3' en parallèle du rejeu (chef de projet)

La règle « une seule tâche lourde à la fois » est assouplie : le final est terminé et le rejeu du
diagnostic est limité par le réseau. Garde-fous :

- Test de fumée GPU d'abord (vrais poids du 2B, quelques pas ; pic de VRAM et de RAM notés). RAM
  libre sous 1,5 Go pendant le test : le rejeu est arrêté puis relancé (il reprend par tâche).
- Entraînement : adaptateur et état d'optimisation à chaque demi-époque
  (`training/out_t3/points/`, reprise par `--resume`, vérifiée sur CPU : mêmes pertes qu'un
  entraînement ininterrompu, dropout à 0). VRAM plafonnée à 97 % : erreur plutôt que débordement
  silencieux.
- RAM sous 1 Go : le **rejeu** se met en pause (jamais l'entraînement) et reprend au-dessus de
  3 Go ; pauses notées dans `eval/results/diagnostic_final/pauses.jsonl`. La pause prend effet
  **entre deux étapes** du rejeu (une étape ou un téléchargement en cours se termine).
- Rejeu sous charge : les délais dépassés des tests sont enregistrés et à vérifier dans le
  diagnostic.
- Pas de llama-server pendant l'entraînement. L'évaluation de T3' attend la fin de
  l'entraînement **et** du rejeu.

## T3' : test du pire cas et lancement (26/11, ~02:25)

- 6 144 : mémoire dépassée sur le plus long exemple ; 4 096 : tient (pic alloué 6,31 Gio). 15
  exemples retirés. Écart dans `docs/analyse_prevue.md` § 6. Chaîne d'export (fusion, conversion,
  quantification) **pas encore testée** : si elle échoue après l'entraînement, `--resume` repart du
  dernier point et la rejoue.
- Entraînement complet : `training/out_t3/` (journal `train.log`, courbes `pertes.jsonl`, points de
  reprise `points/`). Durée estimée ~6 h (non mesurée). Reprise : même commande avec `--resume`.
  Commande : `training/.venv-ft/Scripts/python -u -m training.train_lora_2b --model
  data/llm/hf/Qwen3.5-2B --out-dir training/out_t3 --max-length 4096 --llama-cpp-dir
  data/tools/llama-cpp-src/llama.cpp-b12599 --quantize-bin data/tools/llama-cpp/llama-quantize.exe`

## T3' : entraînement terminé (26/11, ~04:42)

- **Arrêt anticipé au pas 174** (fin de l'époque 1, sur 348 prévus). Perte de validation : 1,3385
  avant entraînement ; **1,0723 au pas 87 (meilleur adaptateur, gardé)** ; 1,0926 au pas 174.
  2 782 / 203 exemples, 790 tokens/s, 2 h 03 d'entraînement (hors validations), pic VRAM alloué
  7,76 Go, réservé 8,26 Go. `eval/results/t3/train_report.json`, `pertes.jsonl`.
- **Export réussi** sur ce meilleur adaptateur (fusion, GGUF f16, Q4_K_M 1,29 Go) :
  `training/out_t3/qwen3.5-2b-t3-q4_k_m.gguf`. Le test précoce prévu est donc remplacé par cet
  export réel ; **reste à vérifier le chargement dans llama-server** (après le rejeu).
- **Garde-fou disque franchi** à 04:42 : 148,2 Go < 150 pendant la fusion. Cause principale : le
  fichier d'échange de Windows (`C:\pagefile.sys`, 26,7 Go alloués, RAM libre 238 Mo), non
  modifié. Rejeu arrêté proprement après 12/22 ; intermédiaires de T3' supprimés (f16 et modèle
  fusionné, 7,5 Go, régénérables) ; 169,2 Go libres, rejeu relancé. Le disque virtuel de Podman
  fait 136 Go (non compacté).

## Préchargement des images de dev_easy (chef de projet, 26/11 ~11:35)

`python -u -m scripts.prefetch_t3` (journal `data/e4/prefetch_t3.log`) pendant la génération T3' :
un `podman pull` à la fois, dans l'ordre de passage, jamais la tâche en cours, aucune suppression,
ordre des tâches inchangé. Disque sous 155 Go ou RAM sous 1 Go : pull interrompu ; **suspendu**
puis repris au-dessus de 155 Go et 3 Go de RAM (choix : un arrêt définitif au premier creux de RAM
l'aurait supprimé aussitôt). Aucun effet attendu sur la mesure : les réglages, le prompt et l'ordre
sont inchangés ; seuls le réseau et le disque sont partagés (les délais dépassés des tests restent
enregistrés).

## Ordre après la génération T3' (chef de projet, 26/11 ~09:25)

`t3_eval juger` (9B) → `t3_stats` → explications de référence → juge `gpt-oss-20b`, sans attendre
d'accord. Juge : vérifier qu'il tient en RAM + VRAM (12 Go, déchargement partiel sur le GPU) ; RAM
libre sous 1 Go : **réduire son contexte** plutôt que risquer un plantage. Bilan d'export :
`eval/results/t3/export.json`.

## T3' : évaluation lancée (26/11, ~06:25)

- Chargement vérifié et gabarit identique octet par octet au format d'entraînement sur les serveurs
  2B et 2B + LoRA (`training.check_gabarit`, 2 exemples).
- Base 2B reconstruite par la même chaîne que le LoRA (`training.export_base`).
- `python -m eval.t3_eval generer` (journal `data/e4/t3_gen.log`, reprise par tâche), puis
  `python -m eval.t3_eval juger`, `python -m eval.t3_stats`. Ensuite : explications, juge.

## Diagnostic du final terminé (26/11, ~06:20)

`docs/diagnostic_final.md` (exploratoire). 0/88 candidats résolvent à l'oracle ; 4 reproductions
sur 22 sans fonction de test ; 7 candidats rejetés pour des tests déjà en échec (aucun bon).
Disque : minimum relevé 146,9 Go pendant la fusion de T3' (fichier d'échange).

## File ajoutée le 25/11 (après l'ablation réduite) : explications et T3'

Demande du chef de projet (fine-tuning exigé par le cours ; T1 abandonné, seul T3'). Une seule tâche
GPU/Podman à la fois, points d'étape courts.

1. **Explications** : référence sur les tâches du final (9B, un appel, issue + top 5, sans preuves
   d'exécution) dans `eval/results/baseline_explain/` ; juge `gpt-oss-20b` sur les paires A/B avec
   `eval/explain_eval/` (`f-analyse` fusionnée, `6aef94f`). Modèle épinglé dans `assets.lock`
   (groupe `juge`, ggml-org MXFP4, 11,28 Gio), téléchargement lancé le 25/11 sans GPU.
2. **T3'** : attendre « PRÊT » sur `f-ftdata` (branche absente au 25/11 après-midi) ; fusion, essai
   de fumée, entraînement `training/train_lora_2b.py`, export GGUF, courbes dans `eval/results/t3/`.
3. **Évaluation T3'** : composant reproduction seul, `dev_easy` (39 tâches valides), même prompt et
   même critère pour 2B base, 2B + LoRA et 9B ; IC 95 %, McNemar 2B base contre 2B + LoRA.

**Règle écrite avant la mesure** : T3' est un succès si 2B + LoRA > 2B de base (McNemar rapporté) ;
la comparaison avec le 9B est descriptive.

**Décisions du 25/11 (chef de projet)** :
- le juge reçoit le patch de référence (écart écrit avant la première note,
  `docs/analyse_prevue.md` § 6 ; prompt figé `eval/explain_eval/juge_prompt.md`) ;
- téléchargements T3' autorisés ; environnement séparé `training/.venv-ft` ; aucun calcul GPU
  avant la fin de l'ablation ; garde-fou disque 150 Go libres ;
- `tmp_load.py` et `tmp_load.out` (origine inconnue) déplacés dans `data/archive_inconnus/`
  (hors Git), non supprimés ;
- le pilotage reste dans la session ouverte le 25/11 après-midi ;
- version de référence : même top 5 que A1 (§ 7), pas de nouvel écart ; limite écrite dans le
  rapport § 7 et `analyse_prevue.md` § 5. Variante BM25 seul : optionnelle, seulement s'il reste
  du temps après l'évaluation de T3'.

## T3' : ordre, repli mémoire et corrections du script (25/11, ~16:50)

`f-ftdata` (« PRÊT », `dd65604`) est fusionnée dans `f-agent` ; agent inchangé depuis `gel-agent`
(`src/`, `prompts/`, `eval/sets/`). SHA-256 vérifiés : `t3_train.jsonl` `b10054ce…` (2 796),
`t3_val.jsonl` `c6d6bbbe…` (204), copiés de `autodebug-donnees/data/ft/` dans `data/ft/`.

**Ordre après l'ablation (chef de projet)** : si le juge n'est pas téléchargé, T3' d'abord (essai de
fumée GPU, entraînement complet, export GGUF), puis les explications. Une seule tâche GPU à la fois,
llama-server arrêté pendant l'entraînement.

**Repli si la mémoire GPU (8 Go) est dépassée**, dans cet ordre, chacun noté ici : (1) un exemple par
pas, accumulation pour un lot effectif de 16 (déjà le réglage par défaut) ; (2) contexte 4 096 en
retirant les exemples plus longs (mesuré sur CPU : 14 en entraînement, 1 en validation) ;
(3) en dernier recours, 4 bits (QLoRA), noté comme écart.

**À noter dans `eval/results/t3/`** : débit réel (tokens/s), durée, pic de VRAM, courbes
(`pertes.jsonl`), `train_report.json`.

**Corrections du script avant tout entraînement** (aucune mesure n'existait) :
1. il apprenait sur le texte brut, alors que l'inférence passe par le gabarit de conversation
   (raisonnement désactivé) : chaque exemple est maintenant mis dans ce format ;
2. il exportait les poids du dernier pas : le meilleur adaptateur est rechargé avant la fusion ;
3. la perte d'entraînement n'était pas enregistrée ; débit, durée et VRAM non plus ;
4. le dernier lot incomplet d'une époque était perdu ;
5. un exemple trop long pouvait être tronqué en silence : il est écarté et compté (0 à 6 144) ;
6. arrêt si des poids du modèle de base ne se chargent pas.

Essai CPU dans `training/.venv-ft` (modèle jouet, 2 pas) : réussi. Avec le tokenizer Qwen réel, les
3 000 exemples tiennent dans 6 144 tokens (max 6 032). Chargement des vrais poids et GPU : **non
vérifiés** (après l'ablation).

**Mode réflexion : contrôle du format (25/11, ~16:55, avant tout calcul GPU).**
Réglage de l'évaluation : `autodebug.llm` envoie `chat_template_kwargs: {"enable_thinking": false}` ;
llama-server b12599 est lancé sans option de gabarit ni de raisonnement (gabarit du GGUF). Le
modèle reçoit donc `…<|im_start|>assistant\n<think>\n\n</think>\n\n` ; sans ce réglage il
recevrait `<think>\n` (témoin vérifié). L'entraînement applique le même réglage ; la perte porte
sur la réponse et le `<|im_end|>` seulement, les balises vides étant dans la partie masquée.
`python -B -m training.check_gabarit` (rendu par `/apply-template`, sans inférence) sur les
2 premiers exemples d'entraînement : **identiques octet pour octet** (7 539 et 6 719 octets) et
**token pour token** (1 796 et 1 687). Limite : serveur du **9B** (le seul lancé). Son gabarit est
identique à celui du GGUF 2B épinglé (`7f0e5290…`) ; il ne diffère du gabarit officiel du 2B
(`273d8e0e…`) que par la mise en forme des appels d'outils, non utilisés ici. **À relancer sur le
serveur du 2B** avant l'évaluation.

**Export** : `convert_hf_to_gguf.py` convertit un modèle complet, pas un adaptateur seul (c'est le
rôle de `convert_lora_to_gguf.py`, présent en b12599, non essayé). Seule la version **fusionnée en
Q4_K_M** est gardée ; l'adaptateur reste au format PEFT (`training/out_t3/adapter_best`).

**Évaluation (`f-t3eval` fusionnée, corrigée avant toute mesure, ~17:25)** : juge 9B fixe en
seconde passe ; règle de succès du chef de projet rétablie (le brouillon ajoutait `p < 0,05`) ;
écarts dans `docs/analyse_prevue.md` § 6. Aussi corrigés : images non téléchargées ou serveur
injoignable comptés comme échecs du modèle ; `max_tokens` 1024 au lieu des 1500 de l'agent ; images
jamais retirées. 5 tests et l'essai à blanc passent (CPU).

**Étapes après l'ablation (une tâche GPU/Podman à la fois, aucun autre llama-server avant la fin du
final : sa relance arrête tous les `llama-server.exe`)** :
1. arrêter le llama-server du port 8080 ; vérifier CUDA dans `training/.venv-ft` ;
2. essai de fumée (`--max-steps` faible, `--model data/llm/hf/Qwen3.5-2B`), puis entraînement et
   export (`--llama-cpp-dir data/tools/llama-cpp-src/llama.cpp-b12599 --quantize-bin
   data/tools/llama-cpp/llama-quantize.exe`) ;
3. convertir **la base** par la même chaîne vers `training/out_t3/qwen3.5-2b-base-q4_k_m.gguf` ;
4. `training.check_gabarit` sur le serveur du 2B ;
5. `eval.t3_eval generer`, `juger`, `eval.t3_stats` ; copier courbes, rapport et statistiques dans
   `eval/results/t3/`. Les images `dev_easy` sont à retélécharger (environ 3,5 Go chacune sur
   disque d'après les deux présentes ; durée non mesurée).

**Téléchargements** : ordre inversé, poids Qwen3.5-2B avant le reste du juge (7,5 / 12,1 Go à
16:46), toujours à 300 Ko/s. Pour rester au-dessus de 150 Go libres, les intermédiaires créés par
T3' (modèle fusionné, GGUF f16) seront supprimés après quantification ; ils sont reproductibles.

## Journal de nuit (autonomie complète, à partir du 25/11/2026)

Règles fixées par le chef de projet :
- **Complément à la règle de choix** (la passe 2 a tourné en partie en 16k) : règle commitée sur
  toutes les tâches valides communes, puis sensibilité sur les seules tâches dont les deux passes
  ont tourné en 32k. Accord : cette configuration. Divergence : `secours,fenetres`. Les deux sont
  rapportées (`eval/results/choix_configuration.md`).
- **Final et ablation** : contexte 32k du début à la fin, aucun repli vers 16k ; llama-server
  tombé = relance en 32k, incident noté, agent interrompu relancé (« reprise après incident »).
- **Mémoire** : aucune suite de tests complète pendant une passe ; RAM libre < 1 Go : créer
  `data/PAUSE_AUTRE_AGENT`, le supprimer au-dessus de 3 Go.
- **Erreurs d'infrastructure** sur une tâche : une seule nouvelle tentative, puis marquée et la
  file continue.
- **Enchaînement** : passe 2 -> fusion f-harnais -> validation sans LLM (40) -> retrait du verrou
  -> choix -> gel + tag -> nettoyage -> llama-server 32k -> final (80) -> ablation (30).

### Entrées

- **25/11 04:25** : diagnostic des environnements invalides ; correctif préparé sur la branche
  `f-harnais` (worktree séparé, pour ne pas toucher aux fichiers lus par la passe 2). Verrou
  temporaire `data/e4/ATTENTE_HARNAIS` + `tests/test_attente_harnais.py` (non commité).
- **25/11 04:56** : incident, RAM libre 443 Mo, llama-server relancé en 16k pendant la passe 2.
  Ma suite de tests complète tournait au même moment (cause probable, non certaine).
- **25/11 05:15** : complément à la règle de choix écrit et commité avant la fin de la passe 2.
- **25/11 05:45** : passe 2 terminée (40/40). Choix : toutes les tâches communes (25) désignent
  `secours,fenetres,repro` (reproductions 14 contre 13, résolu 1 et 1) ; les seules tâches en 32k
  (12) donnent l'égalité (résolu 0 et 0, reproductions 7 et 7), donc `secours,fenetres`.
  Divergence : **`secours,fenetres`**. Journal LLM : aucun dépassement de contexte (plus gros
  prompt 7 421 jetons).
- **25/11 05:47** : f-harnais fusionnée ; validation sans LLM : 35/40 valides (15 invalides
  avant, 5 après), avant la correction du parseur (`validation_harnais_avant_parseur.md`).
- **25/11 06:17** : DÉFAUT du parseur : une ligne `FAILED x - message` n'était pas reconnue à
  l'identique et la recherche par préfixe prenait un test voisin réussi (`x_autre`). Un échec
  pouvait compter comme réussite. Corrigé (parseur de SWE-bench-fork : identifiant exact, XFAIL
  réussi). Les « résolu » de dev_easy ont été mesurés avec l'ancien parseur (non re-mesurés) ; la
  configuration choisie reste `secours,fenetres` tant que les tâches en 32k restent à égalité.
- **25/11 06:19** : DÉFAUT bloquant trouvé avant le final : `final.txt` et `ablation.txt`
  viennent de `nebius/SWE-rebench-leaderboard`, que `load_task` ne lisait pas (le final n'aurait
  lancé aucune tâche), et `docker_image` y porte déjà `:latest`. Corrigé, et contrôlé sans LLM sur
  8 tâches leaderboard HORS de tous les ensembles figés (`--echantillon-leaderboard 8`) : aucun
  ensemble figé n'a été exécuté pour mettre le harnais au point.
- **25/11 07:42** : revalidation avec le parseur corrigé : **dev_easy 39/40 valides (2,5 %
  d'invalides ; 15/40 avant)**, seule restante `tophat__syrupy-710` (FAIL_TO_PASS qui passe sans
  patch) ; leaderboard hors ensembles figés 8/8 valides au sens strict.
- **25/11 07:57** : essai des deux agents (32k) sur une tâche leaderboard hors ensembles figés
  (`vndee__llm-sandbox-101`) : A1 et A0 vont au bout, sans erreur d'infrastructure. Résultat non
  conservé. Décision : verrou retiré, file relancée (choix, gel, nettoyage, final, ablation).
- **25/11 07:59** : GEL (`gel-agent` poussé), images dev_easy supprimées (l'espace libre de
  Windows ne bouge pas : disque virtuel de Podman) ; **08:00** final lancé.
- **25/11 12:23** : point d'étape du final : 20/80, aucun incident, 32k, RAM minimale 149 Mo.
  Décision : aucune intervention, la file continue.
- **25/11 14:00** : file ajoutée (explications, T3'). `f-analyse` fusionnée ; `score.py` et
  `loc_pairs.py` reformatés (ruff, barrière de relance de la file) ; juge épinglé et
  téléchargement lancé. Aucun fichier gelé modifié.
- **25/11 14:10** : scripts des explications écrits, non lancés (`baseline_explain.py`,
  `juge.py`). Choix à connaître : le top 5 est celui de la localisation de A1 (kit et rapport
  § 7), repli BM25 ; son **classement peut dépendre de l'exécution** (couverture, pile), même si
  aucune preuve d'exécution n'est donnée au modèle ; un seul appel, sans réessai ; code des
  fonctions pris dans un clone du dépôt public (pas de Podman).
- **25/11 15:20** : `training/.venv-ft` installé (torch 2.11.0+cu128, transformers 5.24.1, peft
  0.22.0, trl 1.18.2 ; `training/requirements-ft.lock`). Unsloth écarté (essai à blanc : il
  remplacerait torch cu128). CUDA non vérifié (après l'ablation). Disque libre 165 Go.
- **25/11 17:10** : point d'étape du final : 40/80, aucun incident, 1 environnement invalide,
  RAM minimale 121 Mo, disque libre 164 Go. Décision : aucune intervention, la file continue.

## 00. Programme F, partie AGENT (branche `f-agent`, 23/11/2026)

Travail en parallèle avec un second agent (worktree `..\autodebug-donnees`, branche `f-donnees` : jouets,
tests cachés, inventaire SWE-rebench, `dev_easy.txt`). **Ce dossier-ci est à moi ; seul moi utilise le GPU,
llama-server et Podman.** Je ne touche pas `tests/fixtures/toybugs/**`, `eval/sets/**`, `eval/inventory_full*`.

- **Base de la branche** : `f-agent` part de la pointe de `ui` (= `main` + l'interface), pas de `main` seul :
  l'interface n'est pas dans `main`, et F0 en a besoin. À la fusion dans `main` (feu vert du chef de projet),
  l'interface y entrera aussi.
- **Incident** : 6 s après la création de `f-agent`, un `checkout main` a été fait dans ce dossier (reflog
  19:17:20, vraisemblablement le second agent préparant son worktree). Aucune perte : une modification
  non commitée de `repair.py`, faite pendant ce laps de temps, a été annulée et refaite sur `f-agent`.
  Vérifier `git branch --show-current` avant tout commit.
- **F0 faite** (`98dae65`) : finitions de l'écran d'analyse. Interprétation des 9 points, que je n'avais
  que sous forme de mots-clés : scores relatifs (au 1er candidat), lignes cohérentes (plage de la fonction,
  ligne fautive dedans), patchs identiques regroupés (Candidat A, B), noms des candidats (glouton /
  échantillonné), carte « Preuve de la correction », attendu / obtenu, durée totale, « Arrêt demandé… ».
  **Le point « défauts » est ambigu : non fait**, à préciser.
- **F3 faite** (code, tests, mesure sur les 3 jouets ; mesure sur les 27 jouets en attente de `f-donnees`) :
  1. localisation de secours quand la reproduction échoue (`RealSteps.localize_fallback`, nœud du graphe) :
     BM25 + signal statique tiré de l'issue (pile collée dans l'issue, identifiants cités), sans exécution ;
  2. contexte du patch : fenêtres autour des fonctions localisées (fichier ≤ 400 lignes : en entier, comme
     avant) ; prompt `generate_patches` v2 ;
  3. contexte de reproduction : chemin d'import réel + 1 ou 2 tests existants du module ; prompt
     `reproduce` v3. L'index excluant les tests, `RepoIndex.tests_for` est vide : les tests voisins sont
     trouvés par nom de fichier (`_tests_for_stem`).
  Code : `src/autodebug/context.py` (fonctions pures), drapeau `f3=` de `RealSteps` / `run_case`
  (`--sans-f3` côté banc) pour l'avant / après avec le même code.
- **Banc des jouets** (`eval/toybugs_eval.py`) : lit le contrat du second agent (`issue.md`,
  `oracle/patch.diff`, `oracle/test_hidden.py`, `meta.json`), tolère les 3 anciens jouets ; cible du rang
  dérivée du patch de référence (symbole + fichier pour les nouveaux cas) ; « corrige vraiment » =
  `test_hidden.py` passe après le patch retenu, sinon « non mesuré » ; résumé par famille et difficulté ;
  `--verifier` (sans LLM : existants verts, test caché rouge puis vert avec la référence).
- **Mesure F3 avant / après, 3 jouets, 9B** (`eval/results/toybugs_eval_9b_f3_{avant,apres}.json`) : **résultats
  identiques** (reproduction 3/3, rang 1 : 2/3, explication 3/3, patch vérifié 3/3 ; 58,7 s contre 52,6 s). Les
  3 jouets sont trop faciles : effet plafond, F3 n'est ni confirmée ni infirmée. « Corrige vraiment » : non
  mesuré (pas de test caché). La mesure utile viendra des 27 jouets (familles, difficultés) puis de tuning.
- **F1 en cours** : `eval.e4_reeval_a0` (9 tâches avec diff, sans LLM) lancé le 23/11 à 19:23.
- **À faire** : fusion de `f-donnees` (quand « prêt » : hash, fusion sans rebase, `--verifier`, mesure F3 sur
  les 27), porte vers F4, nuits F4. **Rien n'est fusionné dans `main` ; `f-agent` n'est pas poussée.**

## 000. RÈGLE DE DÉCISION F3 (fixée le 23/11/2026, AVANT lecture des passes de mesure)

Passes sur les 27 jouets, 9B, `eval.toybugs_eval --f3 <...>` : `aucune` (état d'origine), `secours`,
`fenetres`, `repro` (chaque correction seule), `aucune-bis` (« aucune » relancée à l'identique), et « toutes »
(passe `9b_27_apres` du 23/11, les trois activées ; valide malgré le défaut du drapeau, qui ne touchait que
la passe « avant »). Les résultats des passes n'ont PAS été lus au moment de l'écriture de cette règle.

- **Bruit B** = nombre de jouets, parmi les 24 nouveaux, dont « corrige vraiment » change entre `aucune`
  et `aucune-bis` (un jouet qui bascule dans un sens ou dans l'autre compte 1). Les basculements des
  autres mesures sont rapportés à titre indicatif. B vient d'une seule paire de passes : c'est une
  estimation grossière, écrite comme telle.
- **Critère principal** : « corrige vraiment » sur les 24 nouveaux jouets, chaque correction comparée à
  `aucune`. Effet net = (jouets faux → vrai) − (jouets vrai → faux). Perte nette = −effet net si négatif.
- **GARDÉE** si effet net ≥ 0, ou si sa perte nette ne dépasse pas B.
- **DÉSACTIVÉE** si sa perte nette dépasse B.
- **En cas de doute** (écart dans le bruit), on garde les corrections justifiées par un défaut avéré :
  `secours` (localisation absente quand la reproduction échoue) et `fenetres` (code fautif invisible
  au-delà de 400 lignes). Lecture retenue : cette clause ne rend pas `repro` plus indulgente que la règle
  principale (elle est gardée si effet net ≥ 0 ou perte ≤ B, désactivée sinon) ; elle ne sauve ni `secours`
  ni `fenetres` quand la perte dépasse B.
- **Jouets historiques (3)** : la configuration retenue ne doit pas perdre de « corrige vraiment » ni de
  « patch vérifié » par rapport à `aucune` sur ces 3 jouets, sauf pour un jouet qui bascule déjà entre
  `aucune` et `aucune-bis` (bruit).
- **Configuration retenue** = l'ensemble des corrections gardées. Si ce n'est pas une configuration déjà
  mesurée (aucune, une seule, ou toutes), une passe de vérification de cette configuration est lancée et lui
  applique le même critère (perte nette contre `aucune` ≤ B ; historiques non dégradés).
- **PORTE vers F4** : ruff + pytest verts, anti-fuite vert, configuration choisie selon cette règle, aucune
  régression au-delà du bruit (une régression « strictement nulle » n'est pas vérifiable avec ce bruit).
- **Nuits F4 (révisées)** : 1 = A1 (configuration retenue) sur dev_easy (40), images gardées tant que
  l'espace libre dépasse 100 Go ; 2 = A1 « aucune » sur dev_easy (même images : vrai avant / après sur 40
  vrais bugs, McNemar) puis A1 retenu sur tuning (19) ; 3 = A0 sur dev_easy et sur les 8 tâches de tuning
  restantes. Arrêt propre à 08:00 chaque nuit. Les jouets sont trop peu nombreux pour trancher : la mesure
  qui compte est dev_easy.

## 0000000. CADENCE CONTINUE, RÈGLE DE CHOIX, GEL DE L'AGENT, ÉVALUATION FINALE (chef de projet, 25/11/2026)

**Changement de cadence** : plus d'arrêt à 08:00, plus de « nuits ». Une FILE D'ATTENTE CONTINUE, 24 h/24, chaque
calcul enchaîné sur le précédent (`scripts/file_attente.py`, sans `--stop-at` : `e4_night --sans-arret`).
Garde-fous inchangés : ensembles figés (6 hash), anti-fuite, **un seul consommateur Podman / GPU à la fois**,
checkpoints et reprise, garde-fou disque (arrêt propre sous 30 Go, images gardées au-dessus de 100 Go libres),
**pas de fusion dans `main` sans feu vert**.

### RÈGLE DE CHOIX de la configuration (écrite et commitée le 25/11/2026, ~03:10, AVANT la fin des deux passes)

Au moment de l'écriture : passe 1 (`secours,fenetres`) à 32/40 tâches, passe 2 (`secours,fenetres,repro`) pas
commencée. **J'avais déjà vu des chiffres intermédiaires de la passe 1 (11 tâches valides sur 17 traitées,
0 résolue)** ; la règle ci-dessous ne dépend pas d'eux et ne peut pas être ajustée après coup.
- Comparaison sur les tâches de `dev_easy` **valides dans les DEUX passes** (environnement valide : même
  tâche, mêmes critères).
- **Critère 1** : nombre de tâches résolues (règle stricte), la plus grande valeur gagne.
- **À égalité, critère 2** : nombre de reproductions réussies.
- **Toujours à égalité : `secours,fenetres`** (la plus simple).
- **McNemar** (tâche par tâche, exact) est rapporté mais **ne décide pas** (effectif trop petit).
- Code de la règle : `eval/choisir_configuration.py` (sortie `eval/results/choix_configuration.json`).

### GEL DES PROMPTS ET DE L'AGENT (dès que la configuration est choisie)
Tag Git `gel-agent` (annoté : configuration choisie + SHA-256 des fichiers de `prompts/`), **créé ET poussé
dès que la configuration est choisie** (l'autre agent attend ce tag pour démarrer l'étiquetage), manifeste
`docs/gel_agent.json` (SHA-256 de chaque fichier de `prompts/` et de `src/autodebug/`) et garde-fou
`tests/test_gel_agent.py` : il échoue si un de ces fichiers change. **Plus aucune modification de `src/autodebug/`
ni de `prompts/` ensuite, sauf bug d'infrastructure documenté (jamais un réglage)** ; une telle exception met à
jour le manifeste avec la raison écrite dans `docs/gel_agent.json` (champ `exceptions`). La configuration
gelée est passée explicitement (`--f3`) et enregistrée dans chaque checkpoint.

### ÉVALUATION FINALE (`eval/sets/final.txt`, 80 tâches)
Pour chaque tâche : pull → A1 (configuration gelée) → A0 → harnais (strict et ajusté) → suppression de
l'image. Sans arrêt horaire. Avant le lancement : `docs/analyse_prevue.md` doit être commité et le SHA-256 de
`final.txt` doit valoir `69657ffc…c2b7d4`. **Aucun commentaire sur les résultats avant la fin des 80 tâches**
(points d'étape : avancement, temps restant, incidents, toutes les 20 tâches).

### SUITE
- **Ablation réduite** : 30 premières tâches de `eval/sets/ablation.txt` (ordre du fichier) ; A1 gelé SANS pile
  d'appels ni SBFL (localisation BM25 seule) contre A1 gelé complet, mêmes 30 tâches (interrupteur
  `AUTODEBUG_LOC=bm25`, ajouté AVANT le gel, désactivé par défaut).
- **Analyses de localisation sur `eval/sets/mined_pairs.jsonl`** (BM25 seul, ventilées par nombre de fichiers
  modifiés) : **confiées à l'autre agent** (worktree `..\autodebug-donnees`, branche `f-analyse`) le 25/11 ;
  **retirées de ma file**.
- **Points d'étape** : fin de chaque passe dev_easy, gel, puis toutes les 20 tâches du final.

### ABANDONNÉS (25/11/2026)
`dev_easy_v2` (outils `eval.dev_easy_validity` et `eval.build_dev_easy_v2` gardés mais non utilisés), la passe
« aucune » sur dev_easy, A0 sur dev_easy, la suite de F1 (réévaluation d'A0 sur tuning : 3/9 faites), U3 à U5 de
l'interface.

## 00000000. HARNAIS : installation alignée sur SWE-bench-fork (chef de projet, 25/11/2026)

Infrastructure (hors `src/autodebug/` et `prompts/`), appliquée avant le gel et le final.

- Seule `install` est rejouée dans l'image préconstruite (`eval.swe_harness.procedure_officielle`),
  échec non bloquant ; `packages` / `pip_packages` / `requirements` ne sont plus réinstallés ;
  isolation de build rétablie ; fichiers de données et supprimés non passés à pytest. La même
  spécification sert aux conteneurs des agents.
- VALIDITÉ d'une tâche : tous les FAIL_TO_PASS passent avec le patch de référence ET aucun ne
  passe sans patch. Invalide : exclue sans remplacement, comptée dans le rapport.
- Contrôle sans LLM : `python -m eval.valider_harnais` -> `eval/results/validation_harnais.md`.
- **Non comparables** : dev_easy (ancienne installation) et le final (nouvelle) en taux
  d'environnements valides. Le choix passe 1 / passe 2 reste valide : même ancienne installation.

## 000000. Nuit 1 en cours : environnements invalides, redémarrages de llama-server (24/11/2026)

Demande du chef de projet pour le résumé du matin ; outils prêts, lancés sur les données au fil de la nuit.
- **Hypothèse** (dev_easy tiré du split `test`, invalides = tâches hors split `filtered`) : `python -m
  eval.dev_easy_validity` compare par `instance_id` avec le parquet `filtered` de `data/raw` (celui du
  harnais). **Constat à 23:31 : 40/40 tâches de dev_easy sont dans `filtered`, y compris les 2 invalides**
  (`Delgan__loguru-1306`, `NREL__hescore-hpxml-117` : « installation échouée, rc 1 »). L'hypothèse ne tient
  pas ; le split `test` n'est pas dans `data/raw` de cette copie (appartenance à `test` non re-vérifiée).
  Explication probable (non vérifiée) : après le filtre `docker_image`, le split `test` (6 518 tâches) est
  presque le split `filtered` (6 542).
- **Seuil 25 %** : plus de 25 % d'invalides parmi les tâches traitées => `python -m eval.build_dev_easy_v2`
  (40 tâches, mêmes critères, graine 42, source `filtered` seulement, hors 6 ensembles figés ET dev_easy,
  tâches valides et passées de dev_easy réutilisées, plafond 3 par dépôt, refuse de réécrire un fichier
  existant, SHA-256 dans `eval/results/dev_easy_v2_build.json`). dev_easy reste figé.
- **llama-server** : `python -m eval.night_stats` compte les redémarrages (hors démarrage initial) et la RAM
  libre mesurée juste avant chacun ; plus de 2 => « problème de mémoire » + proposition (contexte 16k,
  `MEM_LIMIT` plus bas). Le message « injoignable » indique désormais la RAM (nuits à partir de la 2).
- À 23:31 : 3 tâches traitées, 2 invalides ; 1 démarrage de llama-server, c'était le démarrage initial.

## 00000. DÉCISION POST HOC sur F3 (chef de projet, 23/11/2026 soir, APRÈS lecture des passes)

**Cette décision n'appartient pas à la règle fixée avant les mesures** (§ 000) : elle la remplace pour la suite.
Constat de la règle : porte F4 non franchie (« toutes » perd 2 > B = 1 sur les 24 nouveaux jouets).

- Les jouets ne peuvent pas tester `secours` (la reproduction y réussit presque toujours) ni `fenetres`
  (aucun fichier de plus de 400 lignes) : leur « perte » est le jouet instable `bug_mutable_notes`. Ces deux
  corrections répondent à des défauts avérés sur de vrais bugs.
- `repro` a un signal négatif sur les jouets, où les imports sont triviaux ; elle visait les imports faux des
  vrais projets (6 échecs sur 11 en E4).
- **Les trois corrections sont donc jugées sur dev_easy (40 vrais bugs), pas sur les jouets.**
- **Limite** : le bruit B = 1 vient d'une seule paire de passes (`aucune` / `aucune-bis`) ; il est
  probablement sous-estimé, ce qui rend la règle trop indulgente.
- **Nuits** (mêmes images, une configuration = un dossier `eval/results/dev_easy_f3_<config>/`) :
  1 = A1 `--f3 secours,fenetres` ; 2 = A1 `--f3 secours,fenetres,repro` (effet de `repro`) ; 3 = A1
  `--f3 aucune` (effet de `secours` + `fenetres`). Comparaisons par McNemar sur les 40 paires (résolu strict
  et ajusté), reproduction, Acc@5. Ensuite seulement : A0 sur dev_easy, F1 (réévaluation d'A0, 3/9 faites,
  arrêtée proprement le 23/11 ; reprise par `eval.e4_reeval_a0`), tuning. **Jamais deux consommateurs Podman
  en même temps** (RAM libre 0,3 Go observée).
- Arrêt propre à 08:00 chaque nuit ; images gardées tant que l'espace libre dépasse 100 Go (une image peut
  dépasser 10 Go) ; arrêt de sécurité sous 30 Go.

## 0000. RÉSULTAT de la règle F3 (23/11/2026, passes du soir ; `python -m eval.f3_decision`)

Données : `eval/results/toybugs_eval_9b_27_f3_{aucune,aucune_bis,secours,fenetres,repro}.json` et
`toybugs_eval_9b_27_apres.json` (= « toutes »), décision dans `eval/results/f3_decision.json`. 24 nouveaux jouets,
critère « corrige vraiment ».

| Correction (contre `aucune`) | faux → vrai | vrai → faux | net | décision (règle) |
|---|---|---|---|---|
| secours | 0 | 1 (`bug_mutable_notes`) | −1 | gardée (perte ≤ B) |
| fenetres | 0 | 1 (`bug_mutable_notes`) | −1 | gardée (perte ≤ B) |
| repro | 1 (`bug_exception_config`) | 2 (`bug_calcul_weight`, `bug_dates_month`) | −1 | gardée (perte ≤ B) |
| toutes | 1 | 3 | −2 | (configuration retenue, voir ci-dessous) |

- **Bruit B = 1** : entre `aucune` et `aucune-bis`, un seul jouet bascule en « corrige vraiment »
  (`bug_mutable_notes`, vrai → faux) ; patch vérifié : 1 basculement ; reproduction, explication, rang : 0.
  `bug_mutable_notes` est vrai dans `aucune` seulement : instable, et il explique à lui seul la « perte » de
  `secours` et `fenetres` (qui ne peuvent pas agir sur lui : sa reproduction réussit ; `fenetres` ne joue que
  sur des fichiers > 400 lignes, aucun jouet n'en a). B vient d'une seule paire de passes.
- **Configuration retenue par la règle** : secours + fenetres + repro = « toutes » (déjà mesurée).
  Jouets historiques : aucune perte hors bruit (3/3 « corrige vraiment » et « patch vérifié » partout).
- **Critère de vérification de la configuration retenue** : perte nette contre `aucune` ≤ B. « toutes » :
  perte nette 2 > B = 1 → **critère non satisfait ; la porte F4 n'est PAS franchie** (« aucune régression au-delà
  du bruit »). La règle ne dit pas quoi faire dans ce cas : décision laissée au chef de projet.
- **Autres mesures (indicatif)** : `secours` : rang top 5 +3 (candidats là où il n'y en avait pas), rien d'autre ;
  `repro` : explication −1, patch vérifié −2, rang 1 −3, rang top 5 −1 (signes tous négatifs, petits effectifs).
- **Nuit 1 non lancée.** Une passe exploratoire `secours,fenetres` (hors règle, post hoc) est lancée pour
  informer la décision ; elle ne change pas la règle ni ce constat.

## 0. Interface graphique (branche `ui`, en cours)

- Mission : interface locale (FastAPI + Jinja2 + HTMX, ressources embarquées), en 5 phases U1 à U5.
  Détails, captures, choix de design et licences : **`docs/ui.md`**.
- **U1 faite** (22/11/2026) : charte (jetons CSS, thèmes sombre et clair, composants), squelette FastAPI,
  écran Système, guide de style (`/guide`), 29 tests (`tests/test_ui.py`), captures `docs/ui/`.
  Lancement : `python -m uv run autodebug ui` → http://127.0.0.1:8765 (127.0.0.1 seulement).
  Captures : `python -m uv run --extra uishots python -m scripts.ui_screenshots`.
- **U2 en attente du feu vert du chef de projet** (analyse en direct + rapport, bugs jouets ; émetteur
  d'événements branché sur le pipeline sans en changer la logique ; test d'anti-fuite de l'écran).
- Dépendances ajoutées : `fastapi`, `uvicorn`, `jinja2` (principales) ; `playwright` (extra `uishots`).
  Installation : `python -m uv sync --extra dev --extra eval --extra sandbox --extra baseline --extra uishots`.
- **Retours du chef de projet sur U1 traités** (22/11, avant U2) : vitesse réelle par `/metrics`
  (l'interface lance llama-server avec `-Metrics`), repli journal affiché avec sa source ; « Arrêter »
  ne vise que le PID qui écoute sur 8080 (jamais `taskkill /IM`), avec confirmation qui dit si le
  serveur a été lancé par l'interface. Essai réel Démarrer 9B → affichage → Arrêter fait (`docs/ui.md`).
  Défaut préexistant corrigé dans `scripts/llama-server.ps1` : `$ctx` écrasait `[int]$Ctx` (casse
  ignorée par PowerShell) ; paramètres `-Metrics` et `-DataDir` ajoutés (facultatifs).
- **U1b faite** (22/11) : corrections de design après relecture (menu « bientôt », guide en `--dev`,
  `--label-col`, chemins raccourcis avec copie, format de date unique `fmt.py`, jauges « utilisé N % »
  avec alerte à 85 %, boutons Démarrer / Arrêter selon l'état, confirmation avec Annuler focalisé et
  Échap, détails repliés). Captures Système (lancé, confirmation, arrêté) et guide régénérées.
- **U2 faite** (22/11) : émetteur d'événements (`src/autodebug/events.py`, `emitter` facultatif de
  `RealSteps` / `run_case`, sans effet quand il est absent : résultat identique testé), écrans Nouvelle
  analyse (bugs jouets), Analyse en direct (SSE, `static/js/analyse.js`) et Rapport (Markdown / JSON).
  Essai réel 9B sur `bug_pagination` : VÉRIFIÉ en 23 s (`docs/ui.md`, « Essai réel »). Captures dans
  `docs/ui/`. Analyses de l'interface : `data/ui_runs/<id>/` (non versionné).
- Tests : 218 réussis (153 + 65 de l'interface), 1 ignoré (intégration LLM sans serveur) ; ruff propre.
- **Suite : U3 (Historique + relecture) attend le feu vert du chef de projet.**
- Branche `ui` poussée sur origin après N et U1b, puis après U2 (consigne du 22/11).
- **Étape N (nettoyage, 22/11)** : lot de 01:47 archivé (`..\sauvegarde_fichiers_0147.zip`) et supprimé ;
  GGUF 35B supprimé (13,2 Go ; entrée gardée dans `assets.lock`, champ `statut`, re-téléchargeable par
  `fetch_assets --groupe n2`) ; 2B et 9B gardés (hash du 9B vérifié) ; caches `__pycache__`,
  `.pytest_cache`, `.ruff_cache` supprimés hors `.venv/` et `data/`. Aucun fichier suivi supprimé,
  `eval/results/` intact, 6 hash conformes. Espace libre C: : 335,75 Go avant, 349,22 Go après.
- E4 (§ 4–5) n'a pas bougé pendant ce travail.

## 1. Le projet en 10 lignes

autodebug est un agent de débogage autonome pour Python, 100 % local et open source.
À partir d'une issue GitHub et d'un dépôt :
1. il indexe le code (tree-sitter, BM25) ;
2. il écrit un test qui reproduit le bogue ;
3. il localise le code fautif (fusion RRF : BM25, pile d'appels, SBFL Ochiai) et explique la cause ;
4. il propose un patch SEARCH/REPLACE, validé par ce test et par des tests de non-régression.
Pipeline LangGraph : ingest_issue → index_repo → reproduce → localize → explain → generate_patches →
validate → select → report (`src/autodebug/graph.py`, `pipeline.py`).
« A1 » = ce pipeline. « A0 » = baseline mini-swe-agent (MIT), même modèle.
Évaluation de type SWE-bench sur des images Docker (SWE-rebench, SWE-bench-Live), exécutées par Podman.

## 2. Machine et environnement

- Lenovo Legion 5 : i7-13650HX, 16 Go de RAM, RTX 5050 Laptop 8 Go ; Windows 11 natif ; pilote NVIDIA 621.24.
- Dépôt : `C:\Users\toumi\OneDrive\Bureau\autodebug` (OneDrive désactivé). `data/` et `.venv/` sont dans le
  projet et ignorés par Git.
- uv s'appelle via **`python -m uv`** ; `UV_LINK_MODE=copy` est une variable utilisateur.
  Installation : `python -m uv sync --extra dev --extra eval --extra sandbox --extra baseline`.
- LLM : llama.cpp (binaire Windows CUDA 13.5, `data/tools/llama-cpp/`) + **Qwen3.5-9B Q4_K_M**
  (`data/llm/`), modèle de l'agent (décision prise ; le 35B-A3B est écarté : RAM insuffisante).
  Lancement : `powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b [-Ctx 16384]`
  (http://127.0.0.1:8080).
- Conteneurs : Podman Desktop, machine `podman-machine-default` en mode **rootful** (nécessaire pour
  `mem_limit`). Le SDK docker passe par le pipe `npipe:////./pipe/docker_engine`.
  **Si le pipe manque** (« API forwarding … not available ») : supprimer
  `%LOCALAPPDATA%\Temp\podman\podman-machine-default-api.sock`, puis `podman machine stop` et
  `podman machine start`.

## 3. Règles non négociables

- Pas d'Ubuntu ni de distribution WSL ; open source uniquement ; tout en local ; aucune API de LLM distante.
- Ne jamais modifier un fichier texte via PowerShell (Get-Content, Set-Content, redirection) : uniquement
  Python (utf-8, `newline="\n"`) ou les outils d'édition.
- Les ensembles de `eval/sets/` ne changent **jamais**. SHA-256 attendus (vérifiés le 22/11, conformes) :
  - tuning   `8f69332b84f3c36f0fc8c9de732aa0cbe3a61fd8bd5559b4734d88a71fef5dee`
  - final    `69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4`
  - compare  `4f5b748ec7de83f73d25019d4f1f5df31bd40e8eeaf74ca9c472eddb3e43f948`
  - ablation `5e42ac9286fbf175f1adfe7c7f28c68deb9aff0697752e80e676f0777406f9fb`
  - loc200   `ceee797dbbc8e45562baeed4702cb216526c7a014a1e8fa9a33480fe0d3d4aba`
  - synth60  `bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e`
- **Seul `tuning.txt` sert au développement.** compare, ablation et final sont interdits pour l'instant.
- **Anti-fuite** : l'agent n'a jamais accès au patch de référence, au test_patch, ni aux listes
  FAIL_TO_PASS / PASS_TO_PASS (`src/autodebug/task_spec.py::agent_view`, testé par
  `tests/test_a1_guards.py`). Seul le harnais (processus parent d'E4) les lit.
- Ne jamais inventer un chiffre : écrire « non mesuré ». Pour tout ce qui est long : n/total, temps restant
  et checkpoints.

## 4. État exact

| Lot | État | Preuve |
|---|---|---|
| E1 harnais SWE | **fait** : référence 3/3, vide 0/3 (construct-1040, datalad-next-134, sqllineage-550) ; étendu aux tâches SWE-bench-Live | `docs/e1_harnais.md`, `eval/swe_harness.py` |
| E2 A1 dans Podman | **fait** : anti-fuite testé ; reproduction (API publique + juge + 3 essais) ; régime R | `src/autodebug/podman_task.py`, `pipeline.py` |
| E3 baseline A0 | **fait** : mini-swe-agent 2.4.6 + 9B dans le conteneur de la tâche | `eval/a0_minisweagent.py` |
| E4 run A0 / A1 | **partiel : 12/20 terminées** ; évaluations d'A0 **à refaire** (défaut `strip()`) | `eval/results/tuning_a0_a1.md`, `docs/analyse_tuning_a0_a1.md` |

E4 en détail (tuning.txt = 13 tâches SWE-rebench + 7 SWE-bench-Live) :
- **Terminées** (checkpoint dans `eval/results/tuning_a0_a1/`, à ne pas relancer) : sqllineage-550,
  datalad-next-134, einsteinpy-490, hescore-hpxml-190, conan-3012, google-auth-424, favicon-17
  (environnement invalide), mcp-atlassian-407, conan-16870, lstmcpipe-399, pypsa-964, haystack-7681.
- **À refaire** : conan-17387 (interrompue par l'arrêt, voir
  `data/e4/conan-io__conan-17387.interrompu.json`), urllib3-3527 (A1 avait planté : copie hôte),
  conan-18676 (commande de test sans repli).
- **Non lancées** : borg-6683, imbalanced-learn-1016, construct-1040, xsdata-902, python-storage-267.
- **Évaluations d'A0 faussées** (diff passé par `strip()`, d'où `git apply` rc 128) sur les 9 tâches où A0
  a produit un diff. Correctif fait ; réévaluation sans relancer l'agent : `eval.e4_reeval_a0`.
- Résultats partiels : A1 0/11 résolu (environnement valide) ; reproduction 3/11 ; Acc@5 fichier A1 3/11
  contre BM25 8/11 ; A0 non mesuré (2 tâches mesurées : 0/2). Chiffres partiels, ensemble de
  développement.

## 5. Reprendre E4 depuis les checkpoints

Prérequis :
1. `podman machine start`, puis `podman ps` (pipe manquant : voir § 2).
2. llama-server 9B dans une fenêtre à part :
   `powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b` ;
   `http://127.0.0.1:8080/health` doit répondre `{"status":"ok"}`.
3. Vérifier les 6 hash (§ 3).

Commandes, depuis la racine du dépôt :
```
python -m uv run python -m eval.e4_reeval_a0
python -m uv run python -m eval.e4_night --stop-at "2030-01-01 00:00"
```
- La première réévalue les diffs d'A0 des tâches terminées : pas de LLM, environ 5 à 15 min par tâche.
- La seconde fait les 8 tâches restantes. Elle saute toute tâche qui a un checkpoint et passe d'abord les
  images présentes. Compter 25 à 50 min par tâche valide.
- Les deux régénèrent le rapport ; `python -m uv run python -m eval.e4_report` le fait seul.
  Journal : `data/e4/e4.log`.

## 6. Suite du programme après E4

1. Analyse des échecs (base : `docs/analyse_tuning_a0_a1.md`), une fois A0 réévalué et E4 complet.
2. Amélioration de la reproduction (piste 1 de l'analyse), puis du contexte de patch (piste 2), mesurées
   sur tuning.txt uniquement.
3. Recherche dense (Qwen3-Embedding-0.6B, groupe `embed` de `scripts/fetch_assets.py`, non téléchargé).
4. Test de fumée LoRA.
5. Paires minées.

## 7. Fichiers à lire, dans l'ordre

1. `docs/REPRISE.md` (ce fichier, § 1 à 9)
2. `docs/analyse_tuning_a0_a1.md`
3. `eval/results/tuning_a0_a1.md`
4. `docs/e1_harnais.md`
5. `docs/t4_podman.md`
6. `docs/avancement.md` (historique des mesures, sections 9 à 11)
7. `docs/diagnostic_synth60.md`, `docs/synthetique.md`, `docs/incident_acl.md` (contexte)

## 8. Points ouverts connus

- Le diff d'A0 contient le `requirements.txt` écrit par notre script d'installation : pollution à exclure.
- Fichiers d'une « équipe d'agents » apparus le 22/11 vers 01:47, **qui ne viennent pas de cette session**,
  non commités : `CLAUDE.md`, `.claude/`, `.mcp.json`, `roles/`, `work/`, `scripts/run-task.sh`,
  `scripts/gate.sh`, `scripts/merge-task.sh`, `.env.agents.example`, modification de `.gitignore`.
  **Réglé le 22/11 (étape N)** : `CLAUDE.md`, `.claude/`, `roles/`, `work/` déjà déplacés vers
  `..\a_trier_01h47` ; les 5 fichiers restants et le `.gitignore` modifié (avec son diff) archivés dans
  `..\sauvegarde_fichiers_0147.zip` (hors dépôt), puis supprimés ; `.gitignore` restauré. Le
  `.claude/settings.local.json` présent aujourd'hui est celui de Claude Code (autorisations accordées
  pendant la session du 22/11, 12:32), pas du lot de 01:47 : gardé, ignoré par Git.
- Le disque virtuel WSL de Podman ne rétrécit pas tout seul : C: avait 283,7 Go libres le 22/11, contre
  343 Go avant la nuit.

## 9. Git

- Travail E1 à E4 : branche `e-programme`, fusionnée en avance rapide dans `main` le 22/11/2026.
  (Les commits de la nuit après `eeaca6b` avaient atterri sur une branche `essai-agents` créée vers 01:47
  par l'outillage « équipe d'agents » ; elle ne contient que ce travail, au même commit que `main`.)
- Push vers origin : fait le 22/11 après déplacement des fichiers « équipe d'agents » (`CLAUDE.md`,
  `.claude/`, `roles/`, `work/`) vers `C:\Users\toumi\OneDrive\Bureau\a_trier_01h47` par le chef de projet.
  Le reste du lot a été archivé puis supprimé à l'étape N (§ 8) : `git status` ne montre plus que notre
  travail.

---

# Historique (sections 1 à 12, plus anciennes)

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

## 9. Étape R (21 novembre 2026, après redémarrage)

| Point | État |
|---|---|
| 1. Dépôt : `reprise-n1` fusionné dans `main` (fast-forward) et poussé | Fait : `main` = `8f542c7`. Six SHA-256 des ensembles figés vérifiés, tous identiques |
| 2. Hors OneDrive | Fait. `AUTODEBUG_DATA_DIR=C:\dev\autodebug-data` (lu par `src/autodebug/config.py` depuis `.env.local`). Données déplacées : `tools/`, `llm/`, `raw/`, `demo/`, `synth/` (repos, cas synthétiques, `work/`). Les trois actifs n1 restent valides (`fetch_assets --dry-run` : hash OK). Venv : `UV_PROJECT_ENVIRONMENT=C:\dev\autodebug-venv` (variable utilisateur). `.venv` de OneDrive supprimé. `uv sync --extra dev --extra eval` : OK. ruff : OK. pytest : 124 réussis, 1 ignoré (intégration sans serveur) |
| 3. GPU | `nvidia-smi` : pilote 621.24. `llama-server --list-devices` : CUDA0, RTX 5050 (8123 MiB). 2B, `-ngl 99` : pp512 7 686 ± 642 t/s, tg128 147,9 ± 2,0 t/s |
| 4. Podman | Machine initialisée (image ~0,9 Go annoncée) et démarrée. `podman run --rm quay.io/podman/hello` : OK |
| 5. `check_env.ps1` | Seuil fixe remplacé : pilote minimal déduit du binaire épinglé dans `assets.lock` (CUDA 13.x → 580 ; 12.8 → 570 ; autre → AVERT). Avertissement de stockage ajouté (dépôt dans OneDrive et données ou venv aussi). Lancé sans `-NoGpuExpected` : 0 échec, 0 avertissement |
| 6. Documentation | README (mise en place), `.env.local.example`, `docs/avancement.md` (section Machine). Ce bilan |

**Changements de code (étape R)**

- `config.py` : `load_env_local()` lit `.env.local` sans écraser l'environnement ; `DATA_DIR` = `AUTODEBUG_DATA_DIR` ou `<dépôt>/data`.
- Chemins en dur remplacés par `DATA_DIR` : `llm.py` (journal), `eval/inventory.py` (`raw/`), `eval/synth/build_synth60.py`, `run_l3.py`, `verify_cases.py` (clones, venvs, `synth/cases`, `work`).
- `assets.lock` : destinations relatives à la racine des données (`tools/llama-cpp`, `llm`). `fetch_assets.py` résout par défaut dans `DATA_DIR`. Test mis à jour.
- `demo_e2e.ps1` : lit le dossier via `autodebug.config`, repli sur `python -m uv` (pas de binaire `uv` dans le PATH sur ce poste).
- `eval/synth/cases/` (non versionné) : déplacé vers `C:\dev\autodebug-data\synth\cases`. `materialize.py` le régénère à cet endroit.

**Points restants (à traiter avant ou pendant N3)**

- La venv de synthèse `venv-boltons` (copiée, pointait vers OneDrive, sans `boltons`) a été supprimée. `materialize.py` la recrée au besoin : cela demande du réseau (pip). Non mesuré depuis le déplacement : le rejeu des 15 cas (`verify_cases`).
- `eval/synth/repos.json` : la description cite encore `data/synth/repos` et le champ `venv` n'est lu par aucun code. Non modifié (fichier épinglé par commits).
- `UV_LINK_MODE=copy` est nécessaire pour `uv sync` vers `C:\dev` (erreur de liens physiques, os error 396). Documenté dans le README.
- Sur ce poste, `uv` s'appelle par `python -m uv` (aucun `uv.exe` dans le PATH).

## 10. Rapatriement, pilote synth60 et correctif de rapport (21 novembre 2026)

| Point | État |
|---|---|
| Serveur 9B arrêté avant les opérations | Fait |
| ACL DENY sur `synth` et `cases` : diagnostic consigné, retrait | Fait : `docs/incident_acl.md` |
| `synth\` supprimé et régénéré (materialize boltons) | Fait : 15/15, liste conforme à `synth60.txt`, `verify_cases` 15/15 |
| `C:\dev\autodebug-data` déplacé vers `data\` du projet | Fait (renommage). `icacls data /reset /T` appliqué |
| Hash des actifs après déplacement | Fait : llama.cpp, cudart, 2B, 9B, 35B conformes. Embedding non téléchargé (non requis) |
| `.env.local` : `AUTODEBUG_DATA_DIR` vide | Fait : données dans `<dépôt>\data` |
| Venv : suppression de `UV_PROJECT_ENVIRONMENT` et de `C:\dev\autodebug-venv`, recréation de `.venv\` | Fait : `uv sync --extra dev --extra eval` OK |
| `data/` et `.venv/` ignorés par Git | Fait (`git check-ignore`) |
| `C:\dev` supprimé | **Non fait** : suppression bloquée par une protection de l'environnement (« chemin système protégé »). Dossier vide, à supprimer à la main |
| `check_env.ps1` : avertissement OneDrive seulement si le processus tourne | Fait. Résultat : 0 échec, 0 avertissement |
| Ruff, pytest, check_env | Ruff propre ; 128 tests passent (125 + 3 du statut de patch) ; check_env 0/0 |
| README, `.env.local.example`, `docs/REPRISE.md` | Fait |
| Oracle toybugs : critère v2 (au lieu de v1), toybugs rejoués 2B CPU et 9B GPU | Fait (section 10 de `docs/avancement.md`) |
| Pilote synth60, 9B GPU, mêmes réglages que le 2B | Fait : `eval/results/l3_9b_gpu/`, rapport `synth60_l3_9b_gpu.md` |
| Rapport : « NON VÉRIFIÉ par reproduction » (JSON, Markdown, comptage à part) | Fait, testé unitairement. Aucun cas du pilote ne le déclenche |
| Décision : 9B = modèle de l'agent, 35B écarté | Consigné dans `docs/avancement.md`, section 10 |

**Résultat clé du pilote** : aucune passe ne retient de patch vérifié sur les 15 cas. Le 9B se heurte à la
validation : ses patchs passent la régression mais échouent la reproduction. Le 2B produit surtout des
timeouts (7/15). Détails et intervalles : `docs/avancement.md`, section 10.

**Changements de code (étape rapatriement)**

- `src/autodebug/pipeline.py` : `statut_patch`, `STATUT_NON_VERIFIE`, champ `statut_patch` dans `run_case`,
  ligne « Patch retenu » dans le rapport Markdown.
- `eval/toybugs_eval.py` : oracle v2 (au lieu de v1), statut du patch, compteurs séparés, options `--model`,
  `--tag`, `--rescore`.
- `eval/synth/run_l3.py` : `AUTODEBUG_L3_DIR` (dossier de résultats), `AUTODEBUG_L3_STOP_AT` (échéance réglable),
  champ `statut_patch` par cas.
- `eval/synth/report_l4.py` : dossier configurable, `patch_detail` (vérifié / NON VÉRIFIÉ, corrections séparées).
- `scripts/check_env.ps1` : avertissement OneDrive seulement si le processus OneDrive tourne.
- `scripts/llama-server.ps1` : nouveau (N2).

**Points à décider**

- Le DENY `Tout le monde (DC)` posé sur le dossier parent `C:\Users\toumi\OneDrive` (hérité par `data\`) n'a pas
  été retiré : il est en dehors du projet. Les créations et suppressions dans `data\` fonctionnent malgré lui.
- `C:\dev` vide : à supprimer à la main.

## 11. Diagnostic synth60 et bac à sable Podman (21 novembre 2026)

- Fusion de `rapatriement` dans `main` (fast-forward, `d1988f7`), note sur l'origine de l'ACL ajoutée à
  `docs/incident_acl.md`. `C:\dev` : supprimé par le chef de projet.
- D : `docs/diagnostic_synth60.md` (sans appel LLM ; branche `diagnostic-synth60`).
- T4 : `docs/t4_podman.md`, `src/autodebug/sandbox_podman.py`, `eval/t4_podman_check.py`. Critère atteint sur 2
  tâches. Machine Podman passée en rootful (réversible avec `podman machine set --rootless`).

## 12. Programme E (nuit du 21 au 22 novembre 2026) — E4 EN COURS

Branche `e-programme`. Reprise après coupure de session à 01:00.

**État des lieux à la reprise (01:10)** : t4-podman et diagnostic-synth60 déjà fusionnés dans main. Travail E1–E3
non commité (commité dans `e-programme`, `7d94a14`). E4 pas commencé. Podman bloqué (socket périmé
`%LOCALAPPDATA%\Temp\podman\podman-machine-default-api.sock` : le pont API Docker ne démarrait pas) :
réparé en supprimant ce fichier puis `podman machine start`. tuning.txt compte **20** tâches (pas 19).

| Lot | État | Preuve |
|---|---|---|
| E1 harnais | **vert** : référence 3/3, vide 0/3 (construct-1040, datalad-next-134, sqllineage-550) | `docs/e1_harnais.md`, `eval/results/e1_harness.json` |
| E2 A1 Podman | **vert** : anti-fuite testé (`tests/test_a1_guards.py`), A1 exécuté de bout en bout sur construct-1040 | `data/e4/smoke_construct.json` |
| E3 A0 | **vert** : mini-swe-agent 2.4.6 + 9B, exécuté sur construct-1040 (48 appels, arrêt au budget de 20 min) | idem |
| E4 | **en cours, sans échéance** (décision du chef de projet, 01:55 : « ne met pas une limite du temps ») ; relancé à 02:03 | `data/e4/e4.log`, `eval/results/tuning_a0_a1/` |

**Choix faits cette nuit**

- SBFL en conteneur : tests associés aux 5 premiers fichiers BM25 (`test_<nom>.py` / `<nom>_test.py`, tout le
  dépôt), 6 fichiers au plus. Régime R = ces tests + tests des fichiers modifiés. Liste vide : régression « non
  exécutée » (sinon pytest lancerait toute la suite).
- Retour au LLM après un test de reproduction refusé : lignes d'erreur (`E …`, `XxxError:`) puis fin de stdout
  (avant : fin de la sortie, noyée sous les avertissements de pytest-asyncio).
- E4 : le harnais passe d'abord (référence résolue, vide non résolu). Sinon « environnement invalide », agents
  non lancés. Images présentes d'abord, image suivante préchargée. A1 : `coverage` installé dans son conteneur.
- Le passage d'essai sur construct-1040 (ancienne version du retour) est archivé, pas compté ; construct est
  refaite dans E4.

**Incident : `git push` interdit depuis 01:47.** Des fichiers d'une « équipe d'agents » sont apparus dans le
dépôt (`CLAUDE.md`, `.claude/settings.json`, `.claude/agents/`, `roles/`, `.env.agents.example`, `.gitignore`).
Ils ne viennent pas de cette session ; `.claude/settings.json` refuse `git push`. Les commits après `eeaca6b`
sont **locaux, non poussés**. Ces fichiers ne sont ni modifiés ni commités par moi.

**Reprendre E4** : llama-server 9B (`scripts\llama-server.ps1 -Model 9b`), puis
`python -m uv run python -m eval.e4_night` (saute les tâches de `eval/results/tuning_a0_a1/`). Rapport seul :
`python -m uv run python -m eval.e4_report`. Journal : `data/e4/e4.log`. Si Podman ne répond pas (pipe
`docker_engine` absent) : supprimer le socket ci-dessus et `podman machine stop` / `start`.

**Mise à jour 02:40 — SWE-bench-Live et enchaînement**

- tuning.txt = 13 tâches SWE-rebench + 7 SWE-bench-Live. Le harnais lit maintenant les deux (`load_task`) ;
  Live : image préinstallée, suite complète (`test_cmds[0]`, repli sur les suivantes), délai 3 600 s, réseau
  gardé dans le conteneur du **harnais** seulement (comme l'évaluation officielle ; agents toujours coupés).
- Validation Live sur pypsa-964 : F2P 1/1, P2P 176/177 ; le P2P restant (`test_netcdf_from_url`) échoue même
  réseau ouvert (URL en 404) → environnement invalide aujourd'hui, comme lstmcpipe-399. La validation urllib3
  lancée en parallèle a été arrêtée (RAM libre 452 Mo) ; le contrôle référence/vide de E4 la remplace.
- Run actuel : les 13 tâches SWE-rebench. `data/e4/enchainer_live.sh` (lancé en arrière-plan) attend sa fin puis
  relance E4, qui traite les 7 tâches Live (journal `data/e4_night_live.out`).
- Si coupure : vérifier qu'aucun `e4_night` ne tourne, puis relancer
  `python -m uv run python -m eval.e4_night --stop-at "2026-11-30 23:59"` (fait rebench et Live restants).

**Mise à jour 06:10 — corrections du harnais et règle ajustée**

- Défauts du harnais trouvés pendant E4, corrigés et testés : dossier de `reqs_path` absent (google-auth-424),
  entrées groupées de `pip_packages` (borg-6683). Leurs checkpoints « invalide » sont archivés dans `data/e4/`
  (`invalide_bug_*`) et les tâches refaites.
- Tâches Live : la référence fait échouer 1 à 5 P2P sur des milliers (urllib3 1811/1816, conan-16870 4031/4032,
  pypsa 176/177 avec URL en 404). Deux mesures sont désormais rapportées : **stricte** (demandée : tous F2P et
  P2P) et **ajustée** (tous F2P + P2P qui passent avec la référence ici). Les agents tournent si la référence
  passe tous les F2P et que le vide ne résout sous aucune règle. Checkpoints de lstmcpipe, urllib3,
  conan-16870 archivés (`data/e4/archives_regle_stricte/`) pour être refaits.
- `data/e4/relancer_apres.sh` relance E4 (code à jour) dès que google-auth-424 est terminée ; journal
  `data/e4_night_final.out`.
