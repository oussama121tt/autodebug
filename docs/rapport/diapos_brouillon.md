# Brouillon de diaporama de soutenance — autodebug

Statut : 17 diapositives, environ 12 minutes de présentation + 5 minutes de démonstration +
5 minutes de questions. Sources utilisées : `docs/rapport/soutenance_plan.md` et
`docs/rapport/sections_methodes.md` (protocole T3' complété par `docs/rapport/t3_section.md`).

> Aucun résultat de `final.txt`, `ablation.txt` ni de leurs checkpoints n'a été lu. Tout résultat
> d'exécution reste `[À COMPLÉTER]`. Les seules valeurs déjà publiées concernent la localisation
> sur les paires minées ; elles seront recopiées depuis `eval/results/loc_pairs/` après vérification,
> jamais estimées ici.

Règle de forme : une idée par diapositive, au plus une figure ou un tableau, 3 à 5 points affichés.

---

## Diapositive 1 — Titre

**Points**
- Un agent Python local qui reproduit, localise, explique et répare un bug.
- 100 % local : llama.cpp + Qwen3.5-9B sur GPU 8 Go, Podman rootful, aucun cloud.
- Évaluation pré-enregistrée sur de vraies tâches, avec ensembles et prompts gelés.
- Démonstration annoncée avec deux entrées : dossier local ou lien GitHub public.

**Figure proposée** : bandeau sobre avec le nom `autodebug`, sous-titre « 100 % local — GPU 8 Go — Podman rootful », référence au rapport en pied de slide.

**Notes orales** : « Je présente un agent de débogage qui reste sur la machine, du modèle à l'évaluation. Je terminerai par une démo sur un dossier local et un lien GitHub. »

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
- Entrée : dossier local ou URL GitHub, puis `ingest → index → reproduce → localize → explain → patches → validate → select → report`.
- Chaque étape émet des événements : un échec est attribuable à un nœud précis.
- Anti-fuite : l'agent ne voit que `instance_id`, `repo`, `base_commit`, `problem_statement`, `docker_image`.
- Deux bacs à sable : instantanés de fichiers en local, conteneur Podman isolé pour les tâches SWE.
- La couche d'entrée `src/autodebug_entree/` reste hors du périmètre gelé.

**Figure proposée** : organigramme du pipeline avec la couche d'entrée en amont ; capture du journal en direct : `docs/ui/analyse-direct-clair.png`.

**Notes orales** : « L'architecture est volontairement découpée. Le journal en direct n'est pas un gadget : c'est ce qui rend chaque décision traçable. »

---

## Diapositive 5 — Étape 1 : entrée et ingestion

**Points**
- Exactement une source : `--repo-path` existant ou `--repo-url` GitHub HTTPS publique.
- Clone superficiel `--depth 1`, référence branche/tag/commit facultative, limite de 500 Mo.
- L'historique cloné est remplacé par `git init` + un commit initial ; un dossier local sans `.git` est copié dans `data/inputs/<nom>/` avant ce traitement.
- L'issue et la spécification forment la vue agent, sans `patch`, `test_patch` ni `FAIL_TO_PASS`.
- Le pipeline reçoit un dossier local ordinaire : aucun nœud ni prompt n'est modifié.

**Figure proposée** : diagramme « dossier local / URL GitHub → résolveur → dossier local git minimal → `run_case` », à produire (`docs/ui/fig_entree.svg`).

**Notes orales** : « Les deux entrées convergent vers le même dossier local. Pour le mode GitHub, on garde un `.git` neuf parce que Podman utilise `git apply` et `git checkout`. »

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
- Taux de reproduction : `[À COMPLÉTER]`.

**Figure proposée** : schéma « issue → test proposé → exécution isolée → juge v2 → test retenu », à produire (`docs/ui/fig_repro.svg`).

**Notes orales** : « Sans test de reproduction validé, la suite n'est qu'une hypothèse. C'est pour cela que le juge v2 vient après l'exécution. »

---

## Diapositive 8 — Étape 4 : localisation RRF

**Points**
- Fusion RRF de trois signaux : BM25, pile d'appels du test de reproduction, SBFL Ochiai.
- Classement au niveau symbole ; le rang d'un fichier est le meilleur rang de ses symboles.
- La variante v4 exclut les tests du corpus BM25 avant IDF et normalisation de longueur.
- Métriques : Acc@1, Acc@5, MRR ; ablation possible avec `AUTODEBUG_LOC=bm25`.
- Résultats et comparaison v1/v4 : `[À COMPLÉTER]`.

**Figure proposée** : graphique en barres Acc@1 / Acc@5 / MRR avec IC 95 %, reconstruit depuis `eval/results/loc_pairs/`.

**Notes orales** : « La localisation combine trois vues complémentaires. Le point important est que l'exclusion des tests change le corpus lui-même, pas seulement le classement final. »

---

## Diapositive 9 — Étape 5 : explication de la cause racine

**Points**
- Fiche RootCause : cause, fichier, symbole, ligne et éléments de preuve.
- Le juge v2 vérifie la cohérence de l'explication avec le test et le code observé.
- Comparaison en aveugle A/B : graine 42, mapping d'anonymisation séparé.
- Grille en quatre critères plus préférence globale, sans étiquette d'origine visible.
- Résultats d'annotation : `[À COMPLÉTER]` ; accord inter-passes et accord humain non mesurés.

**Figure proposée** : flux A/B anonymisé « fiche agent / fiche référence → grille → CSV », à produire (`docs/ui/fig_explication.svg`).

**Notes orales** : « On juge l'explication contre la référence sans savoir d'où vient la fiche. C'est le seul moyen d'éviter que le nom du modèle influence la note. »

---

## Diapositive 10 — Étape 6 : patch, validation et rapport

**Points**
- Éditions SEARCH/REPLACE minimales : extrait exact unique, une ou deux éditions par candidat.
- Le prompt interdit de modifier les tests ou des fichiers hors contexte.
- La validation rejoue reproduction et tests existants ; sinon le patch est marqué « NON VÉRIFIÉ par reproduction ».
- Podman applique avec `git apply` et remet à zéro avec `git checkout -- .` / `git clean -fd`.
- Le harnais applique `test_patch`, lit le résumé `-rA` ; taux strict et ajusté : `[À COMPLÉTER]`.

**Figure proposée** : pipeline « candidats → sandbox → reproduction + non-régression → sélection → rapport », avec capture `docs/ui/rapport-clair.png`.

**Notes orales** : « Un patch n'est accepté que s'il fait passer le test de reproduction sans casser les tests existants. La remise à zéro garantit que les candidats sont indépendants. »

---

## Diapositive 11 — Données et ensembles figés

**Points**
- Sources : SWE-rebench `filtered` et `test`, SWE-bench-Live, leaderboard et 400 paires minées.
- Huit ensembles figés : `tuning`, `final`, `compare`, `ablation`, `loc200`, `synth60`, `dev_easy`, `mined_pairs`.
- SHA-256 vérifiés le 22 novembre 2026 ; empreinte de `mined_pairs` revérifiée par `eval/loc_pairs.py --check`.
- `dev_easy` gardé figé : 39 tâches valides sur 40 après exclusion d'un `FAIL_TO_PASS` passant sans patch.
- `test` n'est pas branché dans l'inventaire ; 14 748 lignes n'ont pas de `docker_image`.

**Figure proposée** : tableau compact des huit ensembles avec taille, rôle et SHA-256 abrégé, reconstruit depuis `sections_methodes.md`, § 3.2.

**Notes orales** : « Les ensembles ne bougent plus. Quand une tâche est exclue, la raison est écrite : c'est la condition pour comparer les variantes. »

---

## Diapositive 12 — Protocole d'évaluation

**Points**
- Pré-enregistrement du 23 novembre : métrique principale = taux résolu, IC 95 % de Wilson.
- Comparaisons appariées par McNemar bilatéral ; sous-groupes de moins de 10 tâches purement descriptifs.
- A1 = pipeline gelé ; A0 = mini-swe-agent 2.4.6, même modèle et même conteneur de tâche.
- Harnais strict : tous les `PASS_TO_PASS` verts ; ajusté : ceux déjà rouges sans patch sont neutralisés.
- Checkpoints JSONL pour la reprise ; une tâche non lancée reste « non mesurée », jamais un échec.

**Figure proposée** : schéma « contrôle de l'environnement → exclusion → A1/A0 → strict/ajusté → statistiques », à produire (`docs/ui/fig_protocole.svg`).

**Notes orales** : « La règle de lecture a été écrite avant les résultats. Les environnements invalides sont comptés à part et ne gonflent pas le dénominateur. »

---

## Diapositive 13 — Résultats : emplacements réservés

**Points**
- Taux A1 / A0, IC Wilson et paires de McNemar : `[À COMPLÉTER]`.
- Localisation Acc@1 / Acc@5 / MRR et ablation BM25 : `[À COMPLÉTER]`.
- Reproduction, explications et validation des patchs : `[À COMPLÉTER]`.
- Aucune estimation, aucun chiffre provisoire de `dev_easy` présenté comme un résultat final.
- Mise à jour seulement après la fin des passes et vérification des empreintes des ensembles.

**Figure proposée** : tableau des sections 6.1 à 6.3 du rapport, cases laissées vides jusqu'à publication.

**Notes orales** : « Cette diapositive est volontairement vide pour l'instant. Elle sera remplie d'un seul bloc, avec la règle de lecture décidée à l'avance. »

---

## Diapositive 14 — Fine-tuning T3'

**Points**
- Objectif : spécialiser seulement le nœud reproduction ; 2B base contre 2B + LoRA, avec le 9B comme référence descriptive.
- Données : 3 000 exemples, 2 796 entraînement et 204 validation, à partir de SWE-smith MIT et SWE-rebench CC BY 4.0.
- Entrée construite avec le template exact `reproduce.md` ; 193 dépôts répartis sans chevauchement train/validation.
- Contrôles anti-fuite : 0 fuite de test cible sur 3 000, 0 intersection avec les huit ensembles, format identique 5/5.
- LoRA `r=16`, `alpha=32`, dropout 0,05, `lr=2e-4`, 2 époques ; succès si taux supérieur et McNemar `p<0,05`. Résultats : `[À COMPLÉTER]`.

**Figure proposée** : schéma « données licenciées → prompts gelés → LoRA 2B → évaluation reproduction seule → règle de succès », à produire (`docs/ui/fig_t3.svg`).

**Notes orales** : « T3' ne réentraîne pas l'agent : il ne touche qu'à la production du test. La règle de succès est binaire et pré-enregistrée, pour éviter de conclure sur un simple écart d'intervalle. »

---

## Diapositive 15 — Démonstration : les deux entrées

**Points**
- Interface « Nouvelle analyse » : Bug jouet historique, Dossier local, Lien GitHub public.
- Option locale : chemin existant → copie dans `data/inputs/<nom>/` si sans `.git` → `run_case` sur la copie.
- Option GitHub : URL + référence facultative → clone superficiel → `.git` neuf → même `run_case`.
- CLI équivalent : `python -m autodebug_entree.cli run --repo-path … --issue …` ou `--repo-url … --ref …`.
- Parcours montré : journal en direct, top-5 de localisation, fiche RootCause, patch, export CSV du kit E.

**Figure proposée** : capture à jour de la page « Nouvelle analyse » montrant les deux modes, puis `docs/ui/analyse-direct-clair.png` et `docs/ui/rapport-clair.png`.

**Notes orales** : « La démo dure cinq minutes. Le LLM local est démarré par l'opérateur avant la séance ; je n'utilise ni `final` ni les étiquettes T. »

---

## Diapositive 16 — Limites et menaces à la validité

**Points**
- Les passes sur `final` et l'ablation ne sont pas terminées : les conclusions restent bornées.
- Biais temporel : 392 paires sur 400 datent de novembre 2026.
- Environnements invalides exclus ; dépendances ou paquets système d'un dépôt GitHub arbitraire non garantis.
- Étiquettes T à une seule passe : accord inter-passes et accord humain non mesurés.
- Anti-fuite testée mais non prouvée par exécution ; appels par type et recherche dense non couverts.

**Figure proposée** : matrice « menace / impact / mitigation » en trois colonnes, à produire (`docs/ui/fig_limites.svg`).

**Notes orales** : « Je préfère énoncer les limites moi-même : elles définissent ce que les chiffres pourront légitimement dire une fois les passes terminées. »

---

## Diapositive 17 — Travaux futurs et synthèse

**Points**
- Terminer les passes, remplir les `[À COMPLÉTER]` et ne publier que les chiffres vérifiés.
- Déposer les explications de référence, lancer le kit E anonymisé et mettre à jour la diapositive 9.
- Compléter T3' : export GGUF Q4_K_M, mesure GPU et décision selon la règle pré-enregistrée.
- Étendre l'indexeur : résolution des appels par type, symboles de module, recherche dense reportée.
- Élargir l'entrée : environnements GitHub plus variés, sous-modules et étiquetage multi-passes.

**Figure proposée** : synthèse en trois puces « harnais valide — localisation mesurée — explications évaluables en aveugle », avec la case résultats laissée `[À COMPLÉTER]`.

**Notes orales** : « Ce qui est déjà solide, c'est le protocole et la traçabilité. Ce qui reste à faire, c'est terminer la mesure et ne pas la sur-interpréter. »

---

## À faire avant projection

1. Terminer les passes, puis remplir les sections 6.1 à 6.3 du rapport et la diapositive 13.
2. Recopier les valeurs de localisation depuis `eval/results/loc_pairs/` après vérification de l'empreinte.
3. Générer les figures marquées « à produire » et vérifier que les captures UI sont à jour.
4. Vérifier qu'aucun mapping d'anonymisation ni résultat de `final` n'apparaît dans les exports projetés.
