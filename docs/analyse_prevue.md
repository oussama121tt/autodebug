# Analyse prévue — pré-enregistrement (23 novembre 2026)

Statut : **écrit avant tout résultat sur `final.txt` et `ablation.txt`**. Aucun de ces deux
fichiers n'a été ouvert pour rédiger ce plan. Les étiquettes, sous-groupes, métriques et règles
de décision ci-dessous sont figés avant les runs ; s'ils changent, la modification sera datée
et justifiée ici, et les deux versions seront rapportées.

Ensembles concernés : `final.txt` (80 tâches) et `ablation.txt` (60 tâches). `tuning.txt` sert
au développement et n'entre pas dans cette analyse. `compare.txt` et `loc200.txt` ne sont pas
concernés par ce plan.

## 1. Étiquettes prévues pour chaque tâche

Chaque tâche reçoit exactement trois étiquettes, plus une justification courte.

### 1.1 Nature : `bug` ou `fonctionnalité`

- **bug** : le patch de référence corrige un comportement existant qui contredisait le contrat
  observable (mauvais résultat, exception, régression) ; l'issue décrit un dysfonctionnement.
- **fonctionnalité** : le patch ajoute une capacité, une option, un endpoint, un paramètre ou
  un comportement qui n'existait pas ; l'issue demande quelque chose de nouveau.
- Règle de départage, dans l'ordre : (1) le patch supprime-t-il une exception ou un résultat
  faux observable avant lui ? → bug ; (2) l'issue parle-t-elle de « ne marche pas », « erreur »,
  « faux », « casse » ? → bug ; (3) le patch introduit-il un nouveau nom public (fonction,
  paramètre, classe, option CLI) absent avant ? → fonctionnalité ; (4) sinon **bug** si le
  comportement antérieur était manifestement contraire à la documentation ou aux tests
  existants, **fonctionnalité** sinon.
- Les patches purement documentaires ou de tests (sans changement de code exécutable) sont
  étiquetés `fonctionnalité` et signalés à part ; ils ne devraient pas figurer dans les
  ensembles (filtre « patch Python »), mais le contrôle est fait.

### 1.2 Famille : une des 12 familles de D1

Les 12 familles sont celles des bugs jouets (`tests/fixtures/toybugs/CRITERES.md`, v3) :

1. borne ; 2. None ou vide ; 3. condition ; 4. constante ou calcul ; 5. exception inattendue ;
6. mauvaise valeur de retour ; 7. API mal utilisée ; 8. types et conversions ; 9. état mutable ;
10. gestion d'erreur ; 11. texte/encodage/regex ; 12. flottants ou dates.

La famille décrit **le mécanisme du défaut ou de l'ajout dans le patch de référence**, pas le
symptôme de l'issue. Une seule famille par tâche. Si aucune ne s'applique raisonnablement, la
tâche reçoit `non classable` (catégorie rapportée à part, jamais fondue dans une des 12) ; le
taux de `non classable` est publié. Règles de départage : le mécanisme le plus spécifique
d'abord (ex. une conversion d'unité fausse est « constante ou calcul », pas « borne ») ; à
égalité, la famille qui explique l'échec du test `FAIL_TO_PASS` ; à égalité, tirage documenté
dans le journal des étiquettes.

### 1.3 Étendue : `1 ligne` / `1 fonction` / `plusieurs fonctions` / `plusieurs fichiers`

Calculée sur le patch de référence, tous fichiers confondus (pas seulement les `.py`) :

- **plusieurs fichiers** : au moins deux fichiers modifiés. Priorité maximale.
- **plusieurs fonctions** : un seul fichier, mais au moins deux fonctions/méthodes distinctes
  contiennent une ligne modifiée (ou une fonction et du code de module).
- **1 fonction** : un seul fichier, une seule fonction/méthode contient toutes les lignes
  modifiées, quel que soit le nombre de lignes ou de hunks.
- **1 ligne** : exactement une ligne de code modifiée (ajoutée ou retirée, hors lignes vides et
  hors commentaires), dans une seule fonction ou au niveau module.

Ordre de priorité : plusieurs fichiers > plusieurs fonctions > 1 fonction > 1 ligne. Les lignes
de `import`, de signature et de docstring comptent comme du code ; les commentaires seuls ne
comptent pas. Un changement de constante au niveau module est « 1 ligne » s'il tient sur une
ligne, sinon « 1 fonction » est impropre : on le classe « 1 ligne » si une seule ligne change,
« plusieurs fonctions » sinon.

## 2. Méthode d'étiquetage

1. **Entrée du proposeur** : l'issue (`problem_statement`), le patch de référence et la liste
   des chemins modifiés. **Jamais** le `test_patch`, les listes `FAIL_TO_PASS`/`PASS_TO_PASS`,
   ni un résultat de run. Le proposeur ne voit pas les métriques.
2. **Proposeur** : LLM local Qwen3.5-9B Q4_K_M via `llama-server` (aucune API distante),
   température 0, sortie JSON stricte `{nature, famille, etendue, justification, confiance}`.
   Deux passes indépendantes (prompts identiques, ordre des tâches mélangé avec la graine 42) ;
   un désaccord entre passes est marqué « à vérifier ».
3. **Vérification humaine** : échantillon aléatoire stratifié par ensemble et par nature
   proposée, **30 tâches par ensemble** (60 au total), graine 42, tiré après l'étiquetage
   automatique. Le chef de projet (ou un délégataire qu'il désigne) corrige les trois
   étiquettes sans voir les résultats de l'agent. **Tous** les cas « à vérifier » et tous les
   `non classable` de l'échantillon sont relus.
4. **Règle de relecture complète** : si le taux d'erreur humaine constaté sur l'échantillon
   dépasse **10 %** pour l'une des trois étiquettes, l'étiquetage humain est étendu à **toutes**
   les tâches des deux ensembles avant toute analyse par sous-groupe.
5. **Consignation** : `data/analysis/labels_final.json` et `labels_ablation.json` (non
   versionnés, chemins locaux), avec pour chaque tâche : étiquettes, source (LLM ou humain),
   version du prompt, date, désaccords. Le SHA-256 des deux fichiers est reporté dans
   `docs/F2_notes.md` (ou un fichier `docs/analyse_labels.md`) **avant** l'ouverture des
   résultats. Une copie du prompt est versionnée dans `prompts/` par l'agent qui possède ce
   dossier.
6. **Anti-fuite** : l'étiquetage est fait par le harnais (processus parent), jamais par l'agent
   évalué ; les étiquettes ne sont jamais injectées dans le contexte de l'agent.

## 3. Analyses prévues

### 3.1 Métrique principale

**Taux résolu** : proportion de tâches où l'agent produit un patch qui passe les `FAIL_TO_PASS`
et les `PASS_TO_PASS` selon la règle d'évaluation du harnais. Une tâche dont l'environnement est
invalide (référence non résolue ou vide résolu) est exclue du dénominateur et comptée à part.
Intervalle de confiance à 95 % de Wilson, par ensemble.

### 3.2 Métriques secondaires

- **Reproduction** : proportion de tâches avec un test de reproduction valide (critères v2 du
  projet), sur les tâches où l'étape a été exécutée.
- **Localisation** : Acc@1, Acc@5 et MRR au niveau fichier et au niveau symbole, mesurés
  seulement quand la localisation a produit une liste ; les échecs de reproduction sont
  rapportés séparément.
- **Explication** : proportion d'explications jugées correctes par le juge v2 (symbole + fichier
  + mots-clés du mécanisme et de l'élément), avec le même juge pour toutes les variantes.
- **Coût et temps** (tertiaire, non utilisé pour classer les variantes) : appels LLM, jetons,
  durée par étape. Ce qui n'est pas mesuré s'écrit « non mesuré ».

### 3.3 Sous-groupes prévus

Pour chaque ensemble, tableau du taux résolu (et des secondaires) par :

1. **nature** (bug / fonctionnalité) ;
2. **famille** (les 12 + non classable) ;
3. **étendue** (les 4 niveaux) ;
4. **source** (SWE-rebench / SWE-bench-Live) ;
5. **mois de création** (regroupé par trimestre si un mois a moins de 5 tâches) ;
6. **dépôt** (tableau complet en annexe, pas d'inférence par dépôt) ;
7. **taille du patch** : nombre de fichiers, de hunks, de lignes modifiées ;
8. **nombre de `FAIL_TO_PASS`** (1, 2, 3 à 5, plus de 5) ;
9. **présence d'un `test_patch`** (oui / non).

Les croisements nature × étendue et famille × étendue sont décrits (effectifs et taux) pour
montrer les confusions possibles ; aucun effet causal n'en sera déduit.

### 3.4 Comparaisons prévues

- **Ablation** : les variantes de l'agent sont comparées entre elles sur les mêmes 60 tâches.
  Test de McNemar bilatéral sur les paires résolu/non résolu quand les tâches sont appariées ;
  sinon différence de proportions avec IC 95 % de Wilson. Les variantes sont décrites par ce
  qu'elles changent (reproduction, localisation, contexte de patch, etc.).
- **Final** : comparaison A1 / A0 (même modèle) sur les 80 tâches, appariée par tâche, même test
  de McNemar ; IC 95 % de Wilson par bras. Le taux A0 est la référence, pas un plancher.
- Aucune comparaison entre `final` et `ablation` (ensembles différents) ; aucun chiffre absolu
  issu de l'ablation (fenêtre contaminable, voir README).
- Les sous-groupes de moins de **10 tâches** sont purement descriptifs (effectifs et taux,
  sans test, mention « non concluant »).

### 3.5 Gestion des données manquantes et des environnements invalides

- Tâche non lancée, interrompue ou sans checkpoint : exclue des dénominateurs, comptée dans
  « non mesuré », jamais comptée comme échec ni comme succès.
- Environnement invalide (référence non résolue, ou vide qui résout) : exclu, avec la raison.
- Si les deux règles d'évaluation stricte et ajustée (voir `docs/REPRISE.md`, E4) diffèrent, les
  deux taux sont publiés ; la règle principale est annoncée avant le run et ne change pas après
  lecture des résultats.
- Aucune imputation.

## 4. Ordre d'exécution et non-regard

1. Étiqueter `final` et `ablation` (LLM + échantillon humain), figer et hasher les étiquettes.
2. Lancer les variantes et l'évaluation, sans lire les résultats détaillés avant la fin.
3. Ouvrir les résultats, produire les tableaux ci-dessus, puis rédiger l'analyse.
4. Les scripts d'analyse seront écrits et commités **avant** l'ouverture des résultats ; toute
   métrique ajoutée après coup sera signalée comme exploratoire.

## 5. Limites annoncées d'avance

- Étiquettes LLM imparfaites, même vérifiées sur un échantillon ; le taux d'accord humain est
  publié.
- Les familles et l'étendue ne sont pas des niveaux de difficulté : elles décrivent le patch,
  pas la difficulté de localisation ou de reproduction.
- Les ensembles `final` et `ablation` restent petits (80 et 60) : les IC seront larges et les
  sous-groupes fins non concluants.
- Aucune conclusion sur un dépôt isolé ni sur un mois isolé.
- Explications (ajouté le 25/11/2026, avant toute explication de référence et toute note) :
  « Le top 5 donné à la version de référence est classé en partie avec l'exécution (SBFL) ; la
  comparaison mesure seulement l'apport des preuves d'exécution DANS le prompt d'explication, et
  sous-estime probablement l'apport total du système. »

## 6. Écarts au protocole

### 25/11/2026 : le juge LLM des explications reçoit le patch de référence

Écrit avant toute note du juge (aucune explication de référence produite à cette date), sur
décision du chef de projet.

- **Avant** : le kit (`eval/explain_eval/README.md`, rapport § 7) réservait le patch de référence
  aux annotateurs humains ; le juge LLM ne le recevait pas.
- **Après** : le juge (`gpt-oss-20b`, GGUF MXFP4 épinglé dans `assets.lock`) reçoit le patch.
- **Raison** : « cause correcte » et « emplacement correct » ne peuvent pas être notés sans
  référence. Le juge note après coup ; il est sans effet sur l'agent.
- **Garde-fous** :
  - le juge lit `paires.jsonl` seulement, jamais `mapping.json` : il ne sait pas quel système a
    produit quelle explication ;
  - ordre A/B tiré au hasard par `build_kit.py`, graine **42**, notée dans `manifeste.json` ;
  - même prompt pour toutes les paires, `eval/explain_eval/juge_prompt.md`, figé avant la
    première note : SHA-256 (fins de ligne LF) `4fb7a072166b6711430da89a32327285a705bdc3512f3a3519e49136030de958` ;
  - réglages identiques pour toutes les paires : température 0, graine 42 ; issue coupée à
    6 000 caractères et patch à 12 000, de la même façon pour A et B.
- **Limite** : l'anonymat porte sur la forme, pas sur le fond. Une explication qui cite un
  résultat d'exécution peut laisser deviner son origine.
- Cette note remplace, pour le juge seulement, la mention « jamais pour le juge LLM ».

### 25/11/2026 : T3', juge du 9B en seconde passe et prompt de reproduction « repro »

Écrit avant toute mesure de T3' (aucun poids entraîné, aucune génération sur `dev_easy`).

**Règle de succès, inchangée** (chef de projet, `docs/REPRISE.md`) : T3' est un succès si
2B + LoRA > 2B de base (McNemar rapporté) ; la comparaison avec le 9B est descriptive. Le brouillon
de `f-t3eval` ajoutait `p < 0,05` : cette condition n'a pas été retenue.

**Écart 1 : jugement différé.**
- **Agent gelé** : le juge est appelé à **chaque essai** qui passe la contrainte d'API publique et
  le critère v2 ; son rejet déclenche l'essai suivant, avec sa raison en retour (3 essais au plus),
  et le juge est le modèle qui écrit.
- **T3'** : seul le modèle qui écrit change ; le juge est **toujours le 9B**. Deux serveurs ne
  tiennent pas en VRAM : passe 1, génération et exécution (retour d'erreur de l'agent pour le JSON
  invalide, l'API privée et le critère v2 ; le premier test qui passe v2 est retenu) ; passe 2, le
  9B juge ce test (même prompt, mêmes variables, température 0). **Un rejet du juge est un échec,
  sans nouvel essai.**
- **Conséquence** : le retour du juge n'existe pour aucune des trois conditions, 9B compris. Les
  taux ne sont pas comparables à ceux de l'agent et le sous-estiment probablement. Le nombre de
  tests passant v2 avant le juge est rapporté à côté.
- **Non retenu** : alterner les serveurs à chaque essai pour garder le retour du juge (jusqu'à six
  passes, conteneurs recréés).

**Écart 2 : contexte de reproduction.** L'évaluation utilise le contexte « repro » (chemins
d'import et tests voisins), celui des exemples d'entraînement. L'agent gelé tourne en
`secours,fenetres`, qui ne l'active pas. Le même prompt sert aux trois modèles.

**Réglages communs** : température 0, 3 essais, contexte 32768, 1500 tokens de sortie,
`enable_thinking: false` (rendu vérifié au démarrage de chaque serveur), mêmes options de
llama-server, Q4_K_M. La base et le LoRA sont convertis des mêmes poids d'origine par la même
chaîne. Un appel du composant par tâche (le graphe de l'agent peut le rappeler ; à température 0,
non mesuré ici). Une erreur d'infrastructure (image, conteneur, serveur) est retentée une fois puis
retirée **pour les trois modèles** ; IC de Wilson et McNemar portent sur les tâches communes.

### 26/11/2026 : ablation arrêtée

Décision du chef de projet, prise **après** lecture des résultats du final (écart à signaler comme
tel).

- **Fait** : ablation réduite (30 tâches, `loc=complete` puis `bm25`) lancée le 26/11 à 01:48,
  arrêtée vers 01:55 pour raison de temps. **0 tâche terminée** (première image encore en
  téléchargement) : aucun résultat, rien n'est compté. L'ablation sur `ablation.txt` n'est pas
  mesurée.
- **Motif** : le temps ; et sur le final les résolutions d'A1 sont nulles (0/79), si bien qu'aucun
  effet mesurable de l'ablation sur les résolutions n'était attendu.
- **À la place** : la comparaison de localisation (A1 contre BM25 seul) est rapportée sur les 79
  tâches à environnement valide du final. Elle ne mesure pas l'effet de la localisation sur le
  reste du pipeline.
- **Final** : résultats acceptés tels quels ; aucune modification de l'agent, aucune nouvelle
  exécution (ce serait choisir après coup). Le diagnostic qui suit
  (`docs/diagnostic_final.md`) est **exploratoire**.

### 26/11/2026 : T3', contexte d'entraînement 4 096 au lieu de 6 144

Écrit **avant** l'entraînement complet et avant toute mesure de T3'.

- **Test du pire cas à 6 144** (RTX 5050, 8 151 Mio ; un exemple par pas, gradient checkpointing
  actif, plus long exemple en premier : 6 032 tokens, dont 5 854 de prompt) : **mémoire dépassée
  dès cet exemple**. 6,05 Gio alloués et 1,03 Gio réservés libres, 1,09 Gio de plus demandés, pour
  7,70 Gio autorisés (pic alloué relevé avant l'échec : 6,98 Gio).
  `eval/results/t3/pire_cas_6144.json`.
- **À 4 096** : les 16 plus longs exemples, un pas d'optimisation et la validation passent ; pic
  alloué **6,31 Gio**, réservé 7,70 Gio (au plafond). `eval/results/t3/pire_cas_4096.json`.
- **Écart** : entraînement à 4 096. Les **15 exemples** plus longs sont retirés (14 d'entraînement,
  1 de validation), aucun n'est tronqué : 2 782 et 203 exemples.
- **Sans effet sur le calcul** (gestion de la mémoire) : couche de sortie appliquée aux seules
  positions de la réponse (perte identique à ``model(**batch).loss`` à 1e-6 près, vérifié sur
  CPU) ; cache GPU vidé après chaque exemple et chaque évaluation ; mémoire plafonnée à 97 %.
- **Évaluation inchangée** : même prompt et même contexte de serveur (32 768) pour les trois
  modèles. Conséquence à signaler : le LoRA n'a vu aucun exemple de plus de 4 096 tokens ; des
  prompts d'évaluation peuvent être plus longs.

### 26/11/2026 : T3', arrêt anticipé et export testé tôt

Écrit à ~02:25, entraînement arrêté pour l'ajouter puis relancé de zéro : **aucune perte de
validation n'avait encore été mesurée** (`pertes.jsonl` vide).

- **Arrêt anticipé, patience 1** : à partir de la fin de l'époque 1 (pas 174 sur 348), si la perte
  de validation d'une demi-époque est supérieure à la meilleure des demi-époques précédentes,
  l'entraînement s'arrête. Le **meilleur** adaptateur est gardé dans tous les cas. La courbe
  complète (`pertes.jsonl`) est rapportée.
- **Export testé tôt** : dès que le rejeu est fini et que la RAM libre dépasse 4 Go, la chaîne
  complète (fusion, conversion GGUF, Q4_K_M, chargement quelques secondes dans llama-server) est
  essayée sur le premier adaptateur sauvegardé, sans arrêter l'entraînement. llama-server y tourne
  **sans le GPU** (`CUDA_VISIBLE_DEVICES=-1`, `-ngl 0`). RAM libre sous 1 Go : le test est
  interrompu, jamais l'entraînement. Les fichiers du test sont supprimés. Ce test ne mesure rien
  sur la qualité du modèle.

### 26/11/2026 : T3', le 2B de base passe par la même chaîne que le LoRA

Écrit **avant** toute mesure sur `dev_easy`.

- **Constat** : la conversion directe des poids d'origine différait du LoRA fusionné hors LoRA —
  18 normes en float32 arrondies en bf16 par la chaîne de fusion (écart maximal relevé 0,003) et
  15 tenseurs de la couche de prédiction multi-tokens, absents du modèle fusionné.
- **Choix** : la base est chargée en bf16, sauvegardée, convertie et quantifiée **comme le LoRA,
  sans adaptateur** (`training/export_base.py`). Vérifié : mêmes 284 tenseurs, mêmes formes et
  types ; **seuls les poids visés par le LoRA diffèrent**.
- **Portée du LoRA** : les MLP des 24 couches et l'attention des 6 couches à attention complète ;
  les 18 couches à attention linéaire n'ont pas de LoRA sur leur attention.
- Empreintes SHA-256 (début) : base `18775d8c64b57371`, LoRA `b22f43a19699b8dc`.

### 26/11/2026 : T3', défaut d'infrastructure du script de génération

Constaté à la 1re tâche, avant tout verdict du juge : un client Podman partagé par les trois
modèles réutilisait une connexion fermée côté Podman (`ConnectionError`, deux essais) pour le
modèle suivant. Corrigé dans `eval/t3_eval.py` (client neuf à chaque essai). **L'essai en erreur
(`Delgan__loguru-1306`, 2B + LoRA) est rejoué** ; sa ligne d'origine est gardée dans
`data/t3_eval/2b-lora/generations_infra_archive.jsonl`. Les générations des deux autres modèles
sont conservées. Aucun changement de prompt, de critère ni de réglage.

### 09/12/2026 : T3', reprise de la génération sous 150 Go libres (seuil d'arrêt 50 Go)

Écrit avant la reprise de la génération (22/39 tâches faites le 26/11, rien n'a tourné depuis).
Le disque C: n'a plus que **103 Go libres** (168 Go à l'arrêt du 26/11) : Docker Desktop
(installé le 26/11 au soir, 19 Go) et Ollama (03/12, 5,5 Go) sont apparus, sans lien avec le
projet ; le disque virtuel de Podman occupe 136 Go pour 9 Go de données. Sa compaction a été
refusée par les permissions de la session. **Décision de l'utilisateur (09/12)** : continuer sous
150 Go. Seuil d'arrêt choisi : **50 Go libres** (contrôlé avant chaque tâche ; le script
supprime l'image après chaque tâche, une seule image présente à la fois). **Sans préchargement**
des images. Seuil réglé par la variable `T3_DISQUE_MIN_GO` (défaut inchangé : 150). Aucun
changement de prompt, de critère, de réglage ni d'ordre des tâches : seul le garde-fou change.

### 09/12/2026 : T3', erreurs d'infrastructure à la reprise (pipe Podman tenu par Docker Desktop)

Constaté à la reprise, avant tout verdict du juge sur ces tâches. Docker Desktop (installé le
26/11 au soir, hors projet) tenait le pipe `npipe:////./pipe/docker_engine` ; au démarrage de la VM,
Podman n'avait donc pas pu l'ouvrir. De 04:20 à 04:25, le script parlait à Docker Desktop. À
04:25, Docker Desktop a été arrêté (demande de l'utilisateur) : le pipe a disparu et les trois
modèles ont échoué sur `nipreps__nibabies-351` et `numba__numba-5527`
(`DockerException: Error while fetching server API version`, 6 lignes, aucune génération). Aucune
tâche n'a été jugée sur une sortie de Docker Desktop. Correction : VM Podman redémarrée (elle
tient de nouveau `docker_engine`). **Les 6 essais sont rejoués** ; leurs lignes d'origine sont
gardées dans `data/t3_eval/<modele>/generations_infra_archive.jsonl`. Aucun changement de prompt,
de critère ni de réglage.

### 09/12/2026 : juge des explications, réglage du serveur de gpt-oss-20b

Fixé après deux essais techniques de chargement et **avant toute note du juge**. Le GGUF
`gpt-oss-20b` MXFP4 (12 Go) ne tient pas entier dans la VRAM de la machine (8 Go). Réglage retenu
pour llama-server : `-ngl 99 -ncmoe 10` (experts MoE de 10 couches sur le CPU), **contexte
20 480**, **un seul slot** (`-np 1`) ; autres options identiques à l'évaluation (`--flash-attn on`,
cache KV `q8_0`). Essai : 7,6 Go de VRAM, invite de 6 263 tokens traitée avec 300 tokens de sortie
en 23 s. Les invites réelles, après coupes, font au plus 17 082 caractères : elles tiennent dans le
contexte avec les 6 000 tokens de sortie. **Prompt (empreinte inchangée), température 0, graine 42
et coupes inchangés** ; seul l'hébergement du modèle est fixé ici (`scripts/chaine_explain.ps1`).

### 09/12/2026 : explications, comparaison sur 21 tâches seulement (limite)

Constaté à la construction du kit, avant toute note. La version de référence a expliqué **79 des
80 tâches** du final (1 ignorée : aucun candidat, ni A1 ni BM25). A1 n'explique que quand il a
reproduit (fiche `RootCause`) : 59 rapports du final n'en ont pas et sont écartés par
`build_kit.py` (liste dans `eval/results/explain/manifeste.json`). **La comparaison A/B porte donc
sur 21 tâches**, celles où A1 a reproduit : sous-ensemble choisi par l'agent, non représentatif du
final, et effectif faible (tests appariés peu puissants). Les résultats sont descriptifs pour ce
sous-ensemble ; ils ne disent rien des 59 autres tâches.

### 09/12/2026 : explications, deuxième annotateur = Claude (LLM), pas un humain

Décision de l'utilisateur, après les notes du juge `gpt-oss-20b`. Le **deuxième annotateur est
Claude** (LLM d'Anthropic, via Claude Code), **pas un humain** : l'accord inter-annotateurs
mesuré (`eval/results/explain/score_2annot/`) est un accord **entre deux LLM**. **L'accord avec
un annotateur humain reste « non mesuré ».**

- **Procédure** : notes posées à partir de `paires.jsonl` seul (issue, candidats, patch de
  référence, explications A et B) et de `grille.md`, une paire après l'autre, avec une
  justification par critère (colonne `commentaire` de
  `eval/results/explain/notes_annotateur2_claude.csv`). Commit des notes (`7f45d31`) **avant** le
  calcul du score à deux annotateurs.
- **Aveugle imparfait, signalé** : avant cette tâche, pendant la vérification de `mapping.json`,
  Claude avait vu **une entrée du mapping** (`apache__iceberg-python-3295` : A = référence),
  le décompte des positions dans `manifeste.json` (A1 en A : 5, référence en A : 16) et le
  **score agrégé du juge** (préférence 4 / 4 / 13 et moyennes par critère). Il n'avait vu aucune
  note du juge par paire. La paire concernée est marquée dans le commentaire.
- **Limite** : l'anonymat porte sur la forme. Les explications A1 peuvent trahir leur origine
  (preuves d'exécution, numéros de ligne cités en série) ; un annotateur, humain ou LLM, peut donc
  deviner la source.
- **Limite** : deux LLM peuvent partager les mêmes biais (style, longueur). Leur accord ne
  remplace pas une annotation humaine.

### 09/12/2026 : toybugs, agent gelé (analyse exploratoire ajoutée après le final)

Ajoutée **après** la lecture des résultats du final, **sans aucune modification** de l'agent
(`gel-agent`, F3 `secours,fenetres`, 9B local) : les 27 toybugs (`tests/fixtures/toybugs/`,
`eval/toybugs_eval.py --f3 secours,fenetres --tag final_gel`) donnent reproduction 23/27, bonne
fonction dans le top 5 27/27, correctif vérifié 23/27 et correct selon l'oracle 20/27
(`eval/results/toybugs_final/`). Bugs contrôlés et synthétiques : descriptif, sans règle de succès.
