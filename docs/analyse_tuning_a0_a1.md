# Analyse — E4 partiel (tuning.txt, 12/20 tâches), A0 contre A1, Qwen3.5-9B

> **Chiffres partiels, ensemble de développement : à ne pas citer comme évaluation.**
> Données : `eval/results/tuning_a0_a1.md` / `.json`, checkpoints `eval/results/tuning_a0_a1/`,
> journal LLM d'A1 `data/e4/a1_journal.jsonl` (non versionné).

## 1. Ce que dit vraiment « 0 »

- **A1 : 0/11 résolu** (environnement valide ; 0/8 en règle stricte). Mesure fiable.
- **A0 : non mesuré.** Un défaut du harnais E4 (diff passé par `strip()`, saut de ligne final perdu,
  `git apply` rc 128 « corrupt patch ») a rendu inapplicables les 9 diffs d'A0. Prouvé sur pypsa-964 :
  le même diff s'applique tel quel (rc 0) et échoue après `strip()` (rc 128). Seules 2 tâches sans diff
  sont mesurées (0/2). **Le « 0/13 pour les deux agents » n'est donc pas établi pour A0.** Les diffs sont
  intacts : `eval.e4_reeval_a0` les réévalue sans relancer l'agent.

## 2. Pourquoi A1 échoue (11 tâches à environnement valide)

Premières causes : **non reproduit 6**, **test faux 2**, **patch faux 3**. Aucune tâche n'atteint
l'évaluation d'un patch retenu.

### Notre pipeline (cause principale)

1. **La reproduction est une porte qui bloque tout le reste.** 8/11 tâches s'arrêtent là, et la
   localisation n'est alors pas calculée : Acc@5 fichier d'A1 3/11, contre **8/11 pour BM25 seul** sur
   le même index. Sur les 3 tâches reproduites, A1 met le bon fichier dans le top-5 dans 3 cas sur 3.
2. **Contexte de reproduction sans tests du dépôt.** L'index exclut les tests, donc le modèle ne voit
   jamais comment les tests existants importent les utilitaires. Sur conan-16870, il importe
   `conans.test.utils.tools` (chemin de conan 1, absent ici) 9 fois sur 9. Sur construct-1040 (passage
   d'essai), il recopie l'extrait de l'issue qui appelle `common()` sans l'avoir défini.
3. **Contexte du patch tronqué.** `generate_patches` ne donne que les **400 premières lignes** du
   fichier désigné par l'explication (`pipeline.py:483`). Sur pypsa-964, la cause est à la ligne 1 540 de
   `pypsa/components.py` : le modèle ne voit pas le code qu'il doit modifier. Sur les 3 tâches reproduites,
   les deux candidats échouent à la fois la reproduction et la régression, ce qui évoque un
   SEARCH/REPLACE non applicable (à vérifier dans le journal).
4. **L'explication peut s'écarter des candidats.** einsteinpy-490 : le fichier de référence est dans le
   top-5, mais l'explication choisit `metric.py` au lieu de `tensor.py`.
5. **Critère « erreur levée par le test lui-même » à vérifier.** Il rejette 9/9 essais sur datalad-134 et
   mcp-atlassian-407. Une partie de ces tests manifeste peut-être le bogue par une exception. Non mesuré.

### Le modèle (9B)

- **Il n'exploite pas le retour d'erreur** : même code d'un essai à l'autre malgré la ligne
  `ModuleNotFoundError` transmise (conan-16870).
- **Connaissance d'API périmée ou inventée** (imports de versions anciennes, helpers inexistants).
- **Lenteur côté A0** : 12 à 30 appels au modèle en 20 min ; 11/11 épisodes A0 épuisent le budget.

### Le harnais

- **Aucun échec d'A1 parmi les 11 n'est dû au harnais** une fois les correctifs faits. Avant correctifs :
  4 classements faux (google-auth-424, borg-6683, conan-18676 en environnement invalide ; urllib3-3527 en
  « reproduction échouée » alors qu'A1 avait planté). Tous corrigés ou archivés, à refaire.
- **A0 : défaut `strip()`** (section 1). Second défaut, pas encore corrigé : le diff d'A0 inclut le
  `requirements.txt` écrit par notre script d'installation (pollution, sans effet attendu sur les tests).
- **Environnements invalides ou fragiles** : favicon-17 (pytest épinglé incompatible) ; lstmcpipe-399 et
  pypsa-964 (ressources externes disparues) ; urllib3-3527 et conan-16870 (1 à 5 P2P en échec avec la
  référence), d'où la règle ajustée.

## 3. Pourquoi A0 n'a rien produit d'évaluable

Modes d'échec (hors évaluation) : **pas de correctif** (scripts et requirements seulement) 6, **patch
candidat** sur un fichier source 3 (einsteinpy, mcp-atlassian, haystack), **pas de patch** 2. Budget de
20 min épuisé 11/11. Les 3 patchs candidats sont les seuls qui pourraient résoudre : non mesuré.
Boucles : non mesuré (trajectoires non sauvegardées).

## 4. Trois pistes pour A1, par impact attendu (non implémentées)

Aucune n'utilise le patch de référence, le test_patch, ni les listes FAIL_TO_PASS / PASS_TO_PASS.

1. **Reproduction ancrée dans le dépôt** (impact attendu : le plus fort ; 8/11 tâches bloquées ici).
   - Joindre au contexte 1 ou 2 fichiers de tests existants proches des fichiers BM25 (imports,
     fixtures, helpers), ainsi que les signatures publiques réelles des symboles candidats.
   - Avant d'exécuter le test, vérifier ses imports dans le conteneur (`python -c "import …"`) et renvoyer
     au modèle les noms introuvables, avec la liste des noms disponibles du module.
   - Revoir le critère « erreur levée par le test lui-même » sur les essais rejetés de la nuit (journal).
2. **Contexte de patch centré sur le code fautif** (impact : 3/3 tâches reproduites bloquées ici).
   - Donner les fonctions candidates en entier (lignes de l'index), ainsi que la sortie d'échec de la
     reproduction, au lieu des 400 premières lignes du fichier.
   - Distinguer, dans la validation, « SEARCH introuvable » de « tests en échec », et renvoyer l'erreur
     au modèle.
3. **Ne plus faire dépendre la localisation de la reproduction** (impact : moyen).
   - Si la reproduction échoue, localiser quand même (BM25 + pile d'appels tirée de l'issue ; Acc@5 BM25
     8/11) et proposer un patch validé par la seule régression, marqué « NON VÉRIFIÉ par reproduction »
     (statut existant). Cela mesure la chaîne localisation → patch sans la porte de reproduction.

## 5. Avant de conclure quoi que ce soit

1. Réévaluer A0 (`eval.e4_reeval_a0`).
2. Finir E4 : conan-17387, urllib3-3527, conan-18676, et les 5 non lancées.
3. Corriger la pollution `requirements.txt` du diff d'A0.
