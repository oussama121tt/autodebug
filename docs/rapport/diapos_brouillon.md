# Brouillon de diaporama de soutenance — autodebug

Statut : 21 diapositives, environ 14 minutes de présentation + 5 minutes de démonstration +
5 minutes de questions. Sources utilisées : `docs/rapport/soutenance_plan.md` et
`docs/rapport/sections_methodes.md` (protocole T3' complété par `docs/rapport/t3_section.md`) ;
les diapositives 14 à 16 s'appuient sur `docs/rapport/sections_resultats.md` et
`docs/diagnostic_final.md`.

> Les résultats du final sont recopiés de `eval/results/final.md`, `docs/REPRISE.md` et
> `docs/diagnostic_final.md` (diagnostic **exploratoire**) ; aucune estimation, aucun checkpoint lu.
> L'entraînement, l'évaluation T3' (résultat négatif, 5/39 contre 6/39) et son analyse
> exploratoire de l'échec sont renseignés, ainsi que les 21 paires d'explications (deux annotateurs
> LLM), ainsi que le complément exploratoire « pré-traitement et embeddings ». Aucune case ne reste
> à compléter : l'accord humain est « non mesuré » (aucun annotateur humain). L'ablation a été arrêtée
> (0 tâche terminée) et est documentée comme écart au protocole.

Règle de forme : une idée par diapositive, au plus une figure ou un tableau, 3 à 5 points affichés.

---

## Diapositive 1 — Titre

**Points**
- Un agent Python local qui reproduit, localise, explique et répare un bug.
- 100 % local : llama.cpp + Qwen3.5-9B sur GPU 8 Go, Podman rootful, aucun cloud.
- Évaluation pré-enregistrée sur de vraies tâches, avec ensembles et prompts gelés.
- Démonstration annoncée sur un bug jouet, puis l'entrée « dossier local ».

**Figure proposée** : bandeau sobre avec le nom `autodebug`, sous-titre « 100 % local — GPU 8 Go — Podman rootful », référence au rapport en pied de slide.

**Notes orales** : « Je présente un agent de débogage qui reste sur la machine, du modèle à l'évaluation. Je terminerai par une démo sur un bug jouet et sur un dossier local. »

---

## Diapositive 2 — Problème et question de recherche

**Points**
- Les API LLM cloud coûtent cher et imposent d'envoyer le code source hors du poste.
- Un bug réel n'est exploitable que si son environnement est reproductible.
- Un patch sans diagnostic lisible est difficile à accepter et à vérifier.
- Question : obtenir diagnostic + patch exploitables sans cloud, tout en restant mesurable ?

**Figure proposée** : schéma minimal « issue + dépôt → agent local → diagnostic + patch », à produire (`docs/ui/fig_probleme.svg`).

**Notes orales** : « Le problème n'est pas seulement de générer du code : c'est de produire une explication vérifiable et un patch testé, sans déplacer le dépôt. »

---

## Diapositive 3 — Cahier des charges et contraintes

**Points**
- Lenovo Legion 5, i7-13650HX, 16 Go de RAM, RTX 5050 Laptop 8 Go, Windows 11 natif.
- Pas de WSL, pas d'API distante, pas de GPU loué ; open source uniquement, fins de ligne LF.
- llama.cpp local avec Qwen3.5-9B Q4_K_M servi sur `127.0.0.1:8080`.
- Podman en mode rootful, nécessaire au `mem_limit` ; réseau coupé après installation.
- Reproductibilité : tag `gel-agent`, prompts et fichiers empreintés dans `docs/gel_agent.json`.

**Figure proposée** : carte des contraintes en quatre bandes « machine / modèle / exécution / gel », à produire (`docs/ui/fig_contraintes.svg`).

**Notes orales** : « Tout le système est dimensionné pour un poste de 8 Go de VRAM. Le gel des prompts et des fichiers permet de dire exactement ce qui a été évalué. »

---

## Diapositive 4 — Architecture globale

**Points**
- Entrée : bug jouet ou dossier local, puis `ingest → index → reproduce → localize → explain → patches → validate → select → report`.
- Chaque étape émet des événements : un échec est attribuable à un nœud précis.
- Anti-fuite : l'agent ne voit que `instance_id`, `repo`, `base_commit`, `problem_statement`, `docker_image`.
- Deux bacs à sable : instantanés de fichiers en local, conteneur Podman isolé pour les tâches SWE.
- La couche d'entrée `src/autodebug_entree/` reste hors du périmètre gelé.

**Figure proposée** : organigramme du pipeline avec la couche d'entrée en amont ; capture du journal en direct : `docs/ui/analyse-direct-clair.png`.

**Notes orales** : « L'architecture est volontairement découpée. Le journal en direct n'est pas un gadget : c'est ce qui rend chaque décision traçable. »

---

## Diapositive 5 — Étape 1 : entrée et ingestion

**Points**
- Source : un dossier local existant (`--repo-path`) ou un bug jouet du dépôt.
- Un dossier local sans `.git` est copié dans `data/inputs/<nom>/`, puis `git init` + un commit initial ; l'original n'est jamais modifié.
- L'issue et la spécification forment la vue agent, sans `patch`, `test_patch` ni `FAIL_TO_PASS`.
- Le pipeline reçoit un dossier local ordinaire : aucun nœud ni prompt n'est modifié.

**Figure proposée** : diagramme « dossier local → copie de travail git minimale → `run_case` » (`docs/ui/fig_entree.svg`).

**Notes orales** : « Le pipeline reçoit toujours un dossier local ordinaire, avec un `.git` neuf pour pouvoir appliquer et annuler les patchs ; l'original de l'utilisateur n'est jamais touché. »

---

## Diapositive 6 — Étape 2 : indexation du dépôt

**Points**
- tree-sitter extrait les symboles Python ; les identifiants snake_case et CamelCase sont découpés.
- Recherche BM25s et graphe d'appels networkx, avec cache indexé par SHA-256 du contenu.
- La recherche générale garde les tests, utiles à la reproduction ; la localisation v4 les exclut du corps BM25.
- `dense.py` ne fournit que l'interface : la recherche dense est reportée et échoue explicitement.
- Limites documentées : appels résolus par identifiant, pas d'analyse de types, symboles de module non indexés par défaut.

**Figure proposée** : schéma « fichiers → symboles → tokens → BM25 + graphe d'appels → cache », à produire (`docs/ui/fig_index.svg`).

**Notes orales** : « L'indexeur est volontairement simple et rapide. Ses limites sont connues et documentées, ce qui évite de surestimer la localisation. »

---

## Diapositive 7 — Étape 3 : reproduction

**Points**
- Le nœud écrit un seul test pytest au format `{"file": "tests/test_repro_*.py", "code": "..."}`.
- Le test est validé par le critère v2, puis jugé cohérent avec l'issue.
- L'exécution se fait dans un instantané local ou un conteneur isolé, puis remise à zéro.
- Le test retenu sert de signal à la localisation et à la validation du patch.
- Taux de reproduction : **22/79** = 28 % [Wilson 95 % : 19 ; 39 %]. `[F]`

**Figure proposée** : schéma « issue → test proposé → exécution isolée → juge v2 → test retenu », à produire (`docs/ui/fig_repro.svg`).

**Notes orales** : « Sans test de reproduction validé, la suite n'est qu'une hypothèse. C'est pour cela que le juge v2 vient après l'exécution. »

---

## Diapositive 8 — Étape 4 : localisation RRF

**Points**
- Fusion RRF de trois signaux : BM25, pile d'appels du test de reproduction, SBFL Ochiai.
- Classement au niveau symbole ; le rang d'un fichier est le meilleur rang de ses symboles.
- La variante v4 exclut les tests du corpus BM25 avant IDF et normalisation de longueur.
- Métriques : Acc@1, Acc@5, MRR ; ablation possible avec `AUTODEBUG_LOC=bm25`.
- Résultats : sur 399 paires, Acc@1 0,5915 [0,5439 ; 0,6391], Acc@5 0,8221 [0,7845 ; 0,8571],
  MRR 0,6914 [0,6542 ; 0,7289] en v1 ; v4 équivalent (McNemar p = 1,0000). Sur le final, Acc@5
  fichier 58/79 contre BM25 57/79, fonction 37/79 contre 34/79. `[F] [L]`

**Figure proposée** : graphique en barres Acc@1 / Acc@5 / MRR avec IC 95 %, reconstruit depuis `eval/results/loc_pairs/`.

**Notes orales** : « La localisation combine trois vues complémentaires. Le point important est que l'exclusion des tests change le corpus lui-même, pas seulement le classement final. »

---

## Diapositive 9 — Pré-traitement et embeddings (complément exploratoire)

**Points**
- `loc200` (199 tâches, vérité connue) ; BM25 v4 de l'agent comme référence, reproduite à l'identique (199/199).
- Pré-traitement : sans mots vides, Acc@5 fichier **0,744 → 0,794** (15 tâches gagnées contre 5, p = 0,041 non corrigé) ; Porter et lemmes WordNet : presque rien.
- Embeddings (dimension 100, moyenne TF-IDF) : Word2Vec et FastText entraînés sur le code, GloVe 6B : Acc@5 fichier **0,51 à 0,52** ; la fusion RRF reste sous BM25 (0,60).
- Voisins de `timeout` : GloVe *halftime, buzzer* ; FastText *recvtimeout, idletimeout* ; 67 % du vocabulaire du code absent de GloVe.
- Lecture : la moyenne de vecteurs efface les mots rares que BM25 exploite ; le choix lexical de l'agent tient.

**Figure proposée** : tableau Acc@5 / MRR des 9 méthodes (rapport § 5.7), voisins en encart.

**Notes orales** : « C'est une étude exploratoire, sans règle de succès : elle sert à montrer ce que le pré-traitement et les embeddings statiques apportent, et pourquoi l'agent garde BM25. »

---

## Diapositive 10 — Étape 5 : explication de la cause racine

**Points**
- Fiche RootCause : cause, fichier, symbole, ligne et éléments de preuve.
- Le juge v2 vérifie la cohérence de l'explication avec le test et le code observé.
- Comparaison en aveugle A/B : graine 42, mapping d'anonymisation séparé.
- Grille en quatre critères plus préférence globale, sans étiquette d'origine visible.
- Résultats : **21 paires** (A1 n'explique que s'il a reproduit) ; préférences A1 4 / référence 4 /
  égalité 13 chez chacun des deux annotateurs ; notes proches (cause 2,81 contre 2,86 ; preuves
  2,14 contre 2,05) ; Wilcoxon non informatif (p ≥ 0,5) ; accord inter-annotateurs kappa 0,19 à
  0,60 selon le critère ; 8 / 8 / 26 sur les 42 annotations. Deux annotateurs LLM, aucun humain :
  accord humain **non mesuré**. `[E]`

**Figure proposée** : `fig_explication.png` et `fig_explications_scores.png` (notes par critère) ; flux A/B anonymisé en rappel.

**Notes orales** : « On juge l'explication contre la référence sans savoir d'où vient la fiche. C'est le seul moyen d'éviter que le nom du modèle influence la note. »

---

## Diapositive 11 — Étape 6 : patch, validation et rapport

**Points**
- Éditions SEARCH/REPLACE minimales : extrait exact unique, une ou deux éditions par candidat.
- Le prompt interdit de modifier les tests ou des fichiers hors contexte.
- La validation rejoue reproduction et tests existants ; sinon le patch est marqué « NON VÉRIFIÉ par reproduction ».
- Podman applique avec `git apply` et remet à zéro avec `git checkout -- .` / `git clean -fd`.
- Le harnais applique `test_patch`, lit le résumé `-rA` ; taux strict **0/73**, ajusté **0/79**. `[F]`

**Figure proposée** : pipeline « candidats → sandbox → reproduction + non-régression → sélection → rapport », avec capture `docs/ui/rapport-clair.png`.

**Notes orales** : « Un patch n'est accepté que s'il fait passer le test de reproduction sans casser les tests existants. La remise à zéro garantit que les candidats sont indépendants. »

---

## Diapositive 12 — Données et ensembles figés

**Points**
- Sources : SWE-rebench `filtered` et `test`, SWE-bench-Live, leaderboard et 400 paires minées.
- Huit ensembles figés : `tuning`, `final`, `compare`, `ablation`, `loc200`, `synth60`, `dev_easy`, `mined_pairs`.
- SHA-256 vérifiés le 22 novembre 2026 ; empreinte de `mined_pairs` revérifiée par `eval/loc_pairs.py --check`.
- `dev_easy` gardé figé : 39 tâches valides sur 40 après exclusion d'un `FAIL_TO_PASS` passant sans patch.
- `test` n'est pas branché dans l'inventaire ; 14 748 lignes n'ont pas de `docker_image`.

**Figure proposée** : tableau compact des huit ensembles avec taille, rôle et SHA-256 abrégé, reconstruit depuis `sections_methodes.md`, § 3.2.

**Notes orales** : « Les ensembles ne bougent plus. Quand une tâche est exclue, la raison est écrite : c'est la condition pour comparer les variantes. »

---

## Diapositive 13 — Protocole d'évaluation

**Points**
- Pré-enregistrement du 23 novembre : métrique principale = taux résolu, IC 95 % de Wilson.
- Comparaisons appariées par McNemar bilatéral ; sous-groupes de moins de 10 tâches purement descriptifs.
- A1 = pipeline gelé ; A0 = mini-swe-agent 2.4.6, même modèle et même conteneur de tâche.
- Harnais strict : tous les `PASS_TO_PASS` verts ; ajusté : ceux déjà rouges sans patch sont neutralisés.
- Checkpoints JSONL pour la reprise ; une tâche non lancée reste « non mesurée », jamais un échec.

**Figure proposée** : schéma « contrôle de l'environnement → exclusion → A1/A0 → strict/ajusté → statistiques », à produire (`docs/ui/fig_protocole.svg`).

**Notes orales** : « La règle de lecture a été écrite avant les résultats. Les environnements invalides sont comptés à part et ne gonflent pas le dénominateur. »

---

## Diapositive 14 — Résultats du final

**Points**
- Résolu A1 : **0/73** en règle stricte, **0/79** en règle ajustée (Wilson 95 % : 0 ; 5 %). `[F]`
- A0 (évaluations fiables) : **3/73** et **3/79** = 4 % [Wilson 95 % : 1 ; 11 %] ; McNemar exact : 3 paires A0 seul / 0 A1 seul, **p = 0,25**. `[F]`
- Reproduction A1 : **22/79** = 28 % [19 ; 39 %] ; **88 candidats** produits, **0 patch sélectionné**. `[F] [R]`
- Localisation Acc@5 : fichier **58/79** (73 %) contre BM25 **57/79** ; fonction **37/79** (47 %) contre **34/79**. `[F]`
- Réserves : environnement invalide 1/80 ; ablation arrêtée (0 tâche terminée, écart § 6) ; T3'
  négatif (5/39 contre 6/39, p = 1,0000) ; aucune estimation. `[F] [P] [R]`

**Figure proposée** : tableau « résolu / reproduction / localisation » recopié de `docs/rapport/sections_resultats.md` §§ 1.1-1.3, et `fig_resultats_final.png` (A0 contre A1) ; aucun checkpoint lu.

**Notes orales** : « Le résultat est négatif : A1 ne résout aucune tâche, A0 en résout trois, avec p = 0,25. Les intervalles sont larges : je ne conclus pas à une supériorité de l'un ou l'autre. »

---

## Diapositive 15 — Bugs contrôlés contre bugs réels

| Agent gelé, même configuration | 27 jouets (contrôlés) | Final : 79 vrais bugs |
|---|---|---|
| Reproduit | 23/27 (85 %) | 22/79 (28 %) |
| Bonne fonction dans le top 5 | 27/27 | 37/79 (47 %) |
| Correct (test caché / harnais) | **20/27 (74 %)**, IC [55 ; 87 %] | **0/79**, IC [0 ; 5 %] |

**Points**
- Mesure exploratoire ajoutée après le final, agent gelé sans modification (512 s pour 27 jouets).
- Jouets : un fichier, quelques fonctions, issue précise ; simples 13/15, difficiles 7/12 corrects.
- Trois correctifs vérifiés par reproduction échouent au test caché : vérifier n'est pas corriger.
- L'écart vient des dépôts réels (taille, issues floues, environnements), pas de la configuration.

**Figure proposée** : le tableau ci-dessus (rapport § 5.3.1, `eval/results/toybugs_final/`).

**Notes orales** : « Le même agent qui corrige trois jouets sur quatre ne résout aucun vrai bug : c'est la meilleure illustration du fil rouge. La chaîne fonctionne ; la difficulté des vrais dépôts dépasse ce que le modèle local sait faire. »

---

## Diapositive 16 — Diagnostic du final — analyse exploratoire

**Points**
- **Exploratoire** : décidé après lecture du final, non pré-enregistré ; aucun chiffre ci-dessous n'est un « résolu par A1 ». `[D]`
- Entonnoir (tâches) : **79 → 22 → 8 → 20 → 2 → 0** — 22 reproductions, 20 avec patch applicable, 2 passant la reproduction, 0 accepté. `[D]`
- Oracle sur 88 candidats : **0/88** résolus en règle stricte et **0/88** en règle ajustée ; le goulot est la **génération du correctif, pas la sélection**. `[D]`
- Deux défauts de validation : **4 reproductions sans fonction de test** ; **7 candidats rejetés pour tests déjà en échec**, et aucun des 7 n'est correct. `[D]`
- Rejeu **44/44** verdicts identiques ; A0 : **41 exécutions sur 79** arrêtées par le contexte, dont **2 des 3 tâches résolues**. `[D]`

**Figure proposée** : entonnoir en texte et tableau court recopiés de `docs/diagnostic_final.md` ; aucune figure générée, mention « exploratoire » conservée.

**Notes orales** : « Ce diagnostic est exploratoire : il ne change ni l'agent ni les résultats. Aucun bon patch n'a été perdu à la sélection, et les deux défauts de validation n'ont ici coûté aucune résolution constatée. »

---

## Diapositive 17 — Fine-tuning T3'

**Points**
- Objectif : spécialiser seulement le nœud reproduction ; 2B base contre 2B + LoRA, avec le 9B comme référence descriptive.
- Données : 3 000 exemples, 2 796 entraînement et 204 validation, à partir de SWE-smith MIT et SWE-rebench CC BY 4.0.
- Entrée construite avec le template exact `reproduce.md` ; 193 dépôts répartis sans chevauchement train/validation.
- Contrôles anti-fuite : 0 fuite de test cible sur 3 000, 0 intersection avec les huit ensembles, format identique 5/5.
- LoRA `r=16`, `alpha=32`, dropout 0,05, `lr=2e-4`, 2 époques prévues ; règle écrite avant mesure : succès si 2B + LoRA > 2B base (McNemar rapporté, sans seuil de p ; `docs/analyse_prevue.md` § 6).
- Entraînement : arrêt anticipé au pas **174/348** ; validation **1,3385 → 1,0723** (pas 87, adaptateur gardé) → **1,0926** ; 2 h 03, pic VRAM 8,26 Go, export Q4_K_M réussi.
- Évaluation reproduction : 2B base **6/39** (15,4 %), 2B + LoRA **5/39** (12,8 %), 9B **17/39**
  (43,6 %, descriptif) ; McNemar 3 / 2, **p = 1,0000** : règle non remplie, **résultat négatif**.
- Analyse exploratoire de l'échec (publiée) : réponses coupées en boucle à 1 500 tokens (2B :
  153/196 appels ; LoRA : 120/183), fixtures apprises (22/63 sorties valides du LoRA contre 1/43
  pour la base), un tiers des prompts des 2B au-delà de 4 096 tokens, 67 % d'entraînement
  synthétique. Causes compatibles avec les fichiers, non démontrées ; le résultat négatif ne change
  pas.
- Pistes (non testées, rapport § 7.8.2) : arrêter les boucles, nettoyer les cibles à fixtures,
  aligner les longueurs, plus de bugs réels, entraîner sur les relances.

**Figure proposée** : `fig_t3_schema.png` ; `fig_t3_resultats.png` pour les taux et le McNemar ; `fig_t3_sources`, `fig_t3_longueurs`, `fig_t3_depots` en annexe.

**Notes orales** : « T3' ne réentraîne pas l'agent : il ne touche qu'à la production du test. La règle de succès est binaire et pré-enregistrée, pour éviter de conclure sur un simple écart d'intervalle. »

---

## Diapositive 18 — Démonstration : bug jouet et dossier local

**Points**
- Pipeline en direct sur `bug_units_kib` (17,9 s le 09/12, patch vérifié par reproduction).
- Interface « Nouvelle analyse » : Bug jouet historique et Dossier local.
- Option locale : chemin existant → copie dans `data/inputs/<nom>/` si sans `.git` → `run_case` sur la copie.
- CLI équivalent : `python -m autodebug_entree.cli run --repo-path … --issue …`.
- Parcours montré : journal en direct, top-5 de localisation, fiche RootCause, patch, export CSV du kit E.

**Figure proposée** : capture à jour de la page « Nouvelle analyse », puis `docs/ui/analyse-direct-clair.png` et `docs/ui/rapport-clair.png`.

**Notes orales** : « La démo dure cinq minutes. Le LLM local est démarré par l'opérateur avant la séance ; je n'utilise ni `final` ni les étiquettes T. »

---

## Diapositive 19 — Limites et menaces à la validité

**Points**
- Le final est terminé (80/80) mais le résultat est négatif ; l'ablation est arrêtée (0 tâche) et la comparaison A1 / BM25 seul sur 79 tâches (fichier 58 vs 57, fonction 37 vs 34) est descriptive ; T3' est négatif (5/39 contre 6/39, p = 1) et son analyse exploratoire ne change pas ce constat ; les explications ont deux annotateurs LLM et l'accord humain est **non mesuré**.
- Biais temporel : 392 paires sur 400 datent de novembre 2026.
- Environnements invalides exclus ; dépendances ou paquets système d'un dépôt arbitraire non garantis.
- Étiquettes T à une seule passe : accord inter-passes et accord humain non mesurés.
- Anti-fuite testée mais non prouvée par exécution ; appels par type et recherche dense non couverts.

**Figure proposée** : matrice « menace / impact / mitigation » en trois colonnes, à produire (`docs/ui/fig_limites.svg`).

**Notes orales** : « Je préfère énoncer les limites moi-même : elles définissent ce que les chiffres peuvent légitimement dire, et ce qu'ils ne disent pas. »

---

## Diapositive 20 — Correspondance avec le programme du cours

| Semaine | Thème | Dans le projet |
|---|---|---|
| S1 | Introduction au NLP | Issue en langage naturel → test, localisation, explication, patch |
| S2 | Pré-traitement | Tokenisation des identifiants ; mots vides, Porter, lemmes évalués (§ 5.7) |
| S3 | Embeddings | Word2Vec, FastText, GloVe évalués sur `loc200` (§ 5.7) |
| S4 | Transformers | Qwen3.5 9B et 2B, gpt-oss-20b en local (llama.cpp) |
| S5 | LLM : avantages et limites | A1 structuré contre A0 libre (0/79 contre 3/79) ; diagnostic |
| S6 | Prompt engineering, RAG, fine-tuning | Prompts figés ; RAG sur le code (BM25, graphe, SBFL) ; LoRA T3' |
| S7 | Validation | Ensembles figés, analyse pré-enregistrée, IC, McNemar, Wilcoxon, kappa |

**Notes orales** : « Chaque semaine du cours a une trace mesurée dans le projet ; le détail est dans la section 1.1 du rapport. »

---

## Diapositive 21 — Travaux futurs et synthèse

**Points**
- Ce qui est établi : harnais valide, localisation mesurée sur 399 paires, final 80/80, T3' évalué sur 39 tâches, explications comparées sur 21 paires.
- Résultat central : A1 **0/79**, A0 **3/79** (McNemar p = 0,25) ; T3' **5/39** contre **6/39** (p = 1,0000) ; aucune supériorité démontrée.
- Fil rouge : la **capacité du modèle local** est le facteur limitant (aucun des 88 candidats ne résout ; explications non meilleures ; 2B à 5-6/39 contre 17/39 pour le 9B) ; la **localisation** (Acc@5 fichier 58/79) et la **reproduction** (22/79) fonctionnent en partie (rapport § 10.0).
- Non mesuré : l'accord humain sur les 21 paires ; l'analyse de l'échec T3' est publiée et reste exploratoire.
- Prochaine étape : faire annoter les 21 paires par un humain ; ne pas relancer l'ablation (0 tâche terminée) et ne pas relire l'analyse T3' comme un nouveau résultat.
- À plus long terme : recherche dense, construction d'environnement (Podman) pour des dépôts arbitraires, étiquetage multi-passes.

**Figure proposée** : synthèse en trois puces « harnais valide — localisation et reproduction en partie — capacité du modèle limitante ».

**Notes orales** : « Ce qui est solide, c'est le protocole et la traçabilité. Les résultats sont négatifs et je les présente comme tels : avec un modèle de 9 milliards de paramètres sur 8 Go de VRAM, retrouver marche en partie, corriger ne marche pas encore. »

---

## À faire avant projection

1. Facultatif : faire annoter les 21 paires par un humain pour mesurer l'accord humain (aujourd'hui « non mesuré ») ; aucune case ne reste à compléter dans le rapport ni le deck.
2. Vérifier que les 19 figures générées sont à jour ; l'ablation reste sans figure (0 tâche terminée).
3. Vérifier que les captures UI sont à jour ; garder le diagnostic de la diapositive 16 sans figure nouvelle.
4. Vérifier qu'aucun mapping d'anonymisation ni checkpoint de `final` n'apparaît dans les exports projetés.
