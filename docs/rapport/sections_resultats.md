# Sections résultats — final (à insérer dans le rapport)

Sources lues sur `origin/f-agent` (pointe `0c5b766`, sauf `[D]` du commit `744e83e`). Aucun chiffre n'est calculé ici : les intervalles de confiance Wilson sont **recopiés** des sources ; aucun n'est marqué « à calculer » car tous étaient déjà publiés. Aucune nouvelle mesure, aucune figure générée.

| Code | Fichier source (sur `origin/f-agent`) | Commit |
|---|---|---|
| `[F]` | `eval/results/final.md` | `bd72e5bbe9db5aec7ea23193aad8405e273b2a73` |
| `[R]` | `docs/REPRISE.md` | `4f789623710455523ef027933068b91cff45051f` |
| `[P]` | `docs/analyse_prevue.md` (§ 6, écarts au protocole) | `bb8d2bdc9ea9f08d309a3587dbd14d7c8bc335e1` |
| `[C]` | `eval/results/diagnostic_final/candidats.json` | `588bbc77d0d6f7723de43c35df35a275c6cd8c0c` |
| `[D]` | `docs/diagnostic_final.md` (sur `origin/f-agent`) | `744e83e02808bf31638d13e6a8516a6d2afda8b3` |

Cadre : `final.txt` (80 tâches), agent A1 au tag `gel-agent`, configuration F3 = `secours,fenetres`, modèle local Qwen3.5-9B Q4_K_M, toutes les exécutions en contexte 32k. `[F] [R]`

## 1. Résultats du final

### 1.1 Résolu : A1 contre A0

| Mesure | Règle stricte | Règle ajustée | Source |
|---|---|---|---|
| Tâches | 73 | 79 | `[F]` |
| Résolu A1 | 0/73 = 0 % [Wilson 95 % : 0 ; 5 %] | 0/79 = 0 % [Wilson 95 % : 0 ; 5 %] | `[F]` |
| Résolu A0 (évaluations fiables) | 3/73 = 4 % [Wilson 95 % : 1 ; 11 %] ; non mesuré : 0 | 3/79 = 4 % [Wilson 95 % : 1 ; 11 %] ; non mesuré : 0 | `[F]` |
| McNemar exact A0 seul / A1 seul | 73 paires, 3 / 0, p = 0,25 | 79 paires, 3 / 0, p = 0,25 | `[F]` |

Règles : **stricte** = patch + test_patch, tous les FAIL_TO_PASS et tous les PASS_TO_PASS passent ; **ajustée** = tous les FAIL_TO_PASS et les PASS_TO_PASS qui passent avec la référence ici. `[F]`

### 1.2 Reproduction et localisation (tâches à environnement valide)

| Mesure | A1 | BM25 seul | Source |
|---|---|---|---|
| Reproduction | 22/79 = 28 % [Wilson 95 % : 19 ; 39 %] | — | `[F]` |
| Acc@5 fichier | 58/79 = 73 % [Wilson 95 % : 63 ; 82 %] | 57/79 = 72 % [Wilson 95 % : 61 ; 81 %] | `[F]` |
| Acc@5 fonction | 37/79 = 47 % [Wilson 95 % : 36 ; 58 %] | 34/79 = 43 % [Wilson 95 % : 33 ; 54 %] | `[F]` |

Une tâche non reproduite a des candidats seulement avec la correction `secours` (liste tirée de l'issue, sans exécuter de test). `[F]`

Premières causes d'échec de A1 : non reproduit 42 ; patch faux 16 ; test faux 15 ; localisation ratée 6. `[F]`

### 1.3 Environnements

- Terminées : **80/80** ; environnement valide : **79/80**, dont **73 au sens strict** ; invalide : **1**. `[F]`
- Tâche invalide : `azure-samples__azure-search-openai-demo-3025` — la suite télécharge un fichier `tiktoken`, impossible hors ligne. `[R]`
- Six tâches valides au sens ajusté seulement : `astronomy-commons__lsdb-1349`, `destine-climate-dt__aqua-2768`, `geopython__pygeoapi-2338`, `mempalace__mempalace-1004`, `pdm-project__pdm-3759`, `tox-dev__tox-3904`. `[R]`
- Installation : `dev_easy` a tourné avec l'ancienne procédure, le final avec la nouvelle (seule `install`) ; les taux d'environnements valides ne sont pas directement comparables. `[F] [R]`

## 2. Réserves honnêtes

- **A0** : 41 exécutions sur 79 s'arrêtent sur `ContextWindowExceededError` (contexte fixé à 32k). `[R]`
- **A1** : aucun patch sélectionné. 22 tâches reproduites, **88 candidats** (2 tours de 2, **62 distincts**). Correction du 26/11 : « 44 candidats » ne comptait que le dernier tour, seul gardé dans les enregistrements. `[R]` ; détail par tâche dans `[C]`.
- **Tests déjà en échec non déduits** : vérifié depuis (§ 4.2, **analyse exploratoire**) : **7 candidats sur 2 tâches** rejetés seulement pour cela, et **aucun des 7 ne résout**. Aucun correctif de l'agent (tag `gel-agent`). `[D]`
- **Ablation arrêtée** : l'ablation réduite (30 tâches, localisation complète puis BM25 seul) est lancée le 26/11 à 01:48 et arrêtée vers 01:55 ; **0 tâche terminée**, aucun résultat compté. Écart signalé au protocole (§ 6). Motif : le temps, et l'absence de résolution de A1 sur le final (0/79), qui rendait aucun effet mesurable attendu sur les résolutions. À la place, la comparaison de localisation A1 / BM25 seul est rapportée sur les 79 tâches valides du final (Acc@5 fichier **58 contre 57**, fonction **37 contre 34**) ; elle ne mesure pas l'effet de la localisation sur le reste du pipeline. `[P] [R] [F]`

## 3. Discussion du résultat négatif

### Ce qui marche

- La **localisation** reste au niveau de BM25 seul, sans le dépasser : Acc@5 fichier 58/79 contre 57/79, Acc@5 fonction 37/79 contre 34/79. `[F]`
- La **reproduction** aboutit sur 22/79 tâches (28 % [19 ; 39 %]) `[F]`, sur des bugs réels récents (SWE-rebench et SWE-bench-Live) avec un modèle local 9B, sans API distante. `[R]`

### Où le pipeline perd les bugs

- **Sélection** : 88 candidats produits (62 distincts), aucun retenu. `[R] [C]` L'oracle du diagnostic donne **0/88 candidats résolus**, en règle stricte comme en règle ajustée : aucun bon patch n'a été perdu à la sélection (§ 4.1). `[D]`
- **Génération** : les causes enregistrées sont patch faux 16, test faux 15, non reproduit 42, localisation ratée 6. `[F]` Le diagnostic conclut, en **analyse exploratoire**, que le goulot est la **génération du correctif** : reproduction sur 22 tâches, patch applicable sur 20, aucun patch accepté (§ 4.4). `[D]`
- **Tests déjà en échec non déduits** : défaut confirmé (7 candidats, 2 tâches), mais aucun des 7 ne résout ; deux reproductions acceptées sur 22 n'ont d'ailleurs aucune fonction de test (§ 4.2). `[D]`

Ces éléments sont décrits en § 4 comme **analyse exploratoire**, sans test statistique : ils ne modifient ni l'agent ni les résultats du final.

### Comparaison prudente avec A0

A0 résout 3/79 (4 %, Wilson 95 % : 1 ; 11 %) contre A1 0/79 (0 %, 0 ; 5 %), McNemar exact p = 0,25. `[F]` Les intervalles sont larges et 41 exécutions de A0 sont tronquées par le contexte 32k `[R]` : la comparaison est à sensibilité limitée des deux côtés. Elle ne permet pas de conclure à une supériorité de l'un ou l'autre système.

### Anti-contamination

Les tâches ont été choisies postérieurement au modèle (consigne du chef de projet) : elles sont donc plus difficiles. C'est une contrainte de protocole, pas une mesure ; aucun chiffre n'en est déduit ici. L'ensemble `final.txt` est figé (SHA-256 `69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4`). `[R]`

## 4. Diagnostic du final — **analyse exploratoire**

Étiquette : **analyse exploratoire**. Décidée après la lecture du final (26/11/2026), non pré-enregistrée ; elle ne change ni l'agent ni les résultats et aucun chiffre ci-dessous n'est un « résolu par A1 » au sens du harnais. Sources : enregistrements du final, journal des appels au modèle et rejeu dans Podman (`eval/diagnostic_final.py`), rapport `[D]`.

**Entonnoir (tâches) : 79 → 22 → 8 → 20 → 2 → 0.** `[D]`

| Étape | Tâches | Source |
|---|---:|---|
| Environnement valide | 79 | `[F] [D]` |
| Reproduction valide (selon l'agent) | 22 | `[F] [D]` |
| … dont bonne fonction dans le top 5 | 8 | `[D]` |
| Explication produite | 22 | `[D]` |
| Patchs générés | 22 | `[D]` |
| Au moins un patch applicable (SEARCH trouvé une fois) | 20 | `[D]` |
| Au moins un patch qui passe le test de reproduction | 2 | `[D]` |
| Au moins un patch accepté (reproduction **et** régression) | 0 | `[F] [D]` |
| Patch sélectionné | 0 | `[R] [D]` |

La ligne « top 5 » est un indicateur, pas un filtre du pipeline : les étapes suivantes portent sur les 22 tâches. `[D]`

### 4.1 Oracle sur les 88 candidats

Harnais officiel (patch du candidat + `test_patch`), un conteneur neuf par tâche ; la référence passe tous les FAIL_TO_PASS sur les 22 tâches. `[D]`

| Résultat | Candidats | Source |
|---|---:|---|
| Aucun FAIL_TO_PASS passé | 60 | `[D]` |
| Une partie des FAIL_TO_PASS | 12 | `[D]` |
| Tous les FAIL_TO_PASS | 4 | `[D]` |
| Patch non applicable | 11 | `[D]` |
| Suite non exécutée (aucun statut lu) | 1 | `[D]` |
| **Résolus — règle stricte** | **0/88** | `[D]` |
| **Résolus — règle ajustée** | **0/88** | `[D]` |

Les 4 candidats qui passent tous les FAIL_TO_PASS sont ceux de `scikit-learn__scikit-learn-33565` (1/1) : ils cassent 3 des 76 PASS_TO_PASS, que la référence passe tous. Ensuite : `vprusso__toqito-1538` (14/15). `[D]`

### 4.2 Deux défauts structurels de la validation

- **Tests déjà en échec non déduits** : la régression exige que tous les tests choisis passent, sans retrancher ceux qui échouaient avant le patch. **7 candidats (2 tâches)** étaient rejetés seulement pour cela : `conan-io__conan-19750` (2 tests en échec avant patch, 3 candidats concernés) et `mempalace__mempalace-1004` (14 tests, 4 candidats). **Aucun des 7 ne résout** : conan 0/1 FAIL_TO_PASS ; mempalace 1/2 et PASS_TO_PASS 26/36. `[D]`
- **Reproductions impossibles à satisfaire** : **4 des 22 reproductions acceptées** sont des scripts **sans aucune fonction de test**, assertions au niveau module (`koxudaxi__datamodel-code-generator-3046`, `pandas-dev__pandas-64816`, `scikit-learn__scikit-learn-33565`, `tobymao__sqlglot-7187`) ; le critère v2 a accepté leur erreur à la collecte (code 2). Même avec un correctif parfait, pytest ne collecterait aucun test (code 5 par construction de pytest, **non vérifié ici par exécution**) : aucun patch ne pouvait être retenu sur ces 4 tâches (16 candidats). Reproductions réellement utilisables : au plus **18 sur 22**. `[D]`

### 4.3 Fiabilité du rejeu et A0

- **Rejeu** : les **44 verdicts enregistrés** au final (dernier tour) sont retrouvés à l'identique (**44/44**). Aucun délai dépassé, aucune erreur d'infrastructure. Le rejeu a tourné en parallèle de T3' : 5 pauses pour RAM basse et 1 arrêt avec reprise ; un garde-fou disque (148,2 Go < 150) l'a arrêté après 12 tâches, puis il a été relancé. Limite : la liste de tests rejouée est celle du dernier tour pour les 4 candidats d'une tâche. `[D]`
- **A0** : **41 exécutions sur 79** s'arrêtent sur un dépassement de contexte (requête de 32 769 à 35 026 tokens pour 32 768), après 118 à 1 153 s (médiane 440 s). Leur diff est récupéré et évalué : 21 contiennent un patch candidat, 12 aucun patch, 8 seulement des fichiers annexes. Les 38 autres : 28 `RepeatedFormatError`, 10 `Submitted`. Les **3 tâches résolues** sont `apache__iceberg-python-3295` et `containers__ramalama-2487` (toutes deux arrêtées sur contexte) et `sqlfluff__sqlfluff-7622` (`RepeatedFormatError`, 35 appels). `[D]`

### 4.4 Conclusion

Le goulot est la **génération du correctif, pas la sélection** : 0 des 88 candidats résout sa tâche au harnais officiel, alors que la reproduction a réussi sur 22 tâches et qu'au moins un patch applicable a été produit sur 20 d'entre elles. Les deux défauts de validation décrits en § 4.2 n'ont ici coûté aucune résolution constatée. Analyse **exploratoire**, descriptive, sans test statistique, portant sur les 22 tâches reproduites ; les défauts ne sont pas corrigés (agent du tag `gel-agent`). `[D]`

## 5. Suite attendue

T3' (reproduction seule, 39 tâches appariées) : 2B + LoRA 5/39 (12,8 %) contre 2B base 6/39
(15,4 %), McNemar 3 / 2, p = 1,0000 ; 9B 17/39 (43,6 %), descriptif. La règle pré-enregistrée
n'est pas remplie : résultat négatif, sans conclusion d'équivalence. L'analyse exploratoire de
l'échec est publiée dans `eval/results/t3/analyse_echec.md` (commit `41389c9`) : réponses coupées
en boucle à 1 500 tokens (2B : 153/196 appels ; LoRA : 120/183), fixtures apprises (22/63 sorties
valides du LoRA contre 1/43 pour la base), un tiers des prompts des 2B au-delà de 4 096 tokens,
67 % d'entraînement synthétique. Ces causes restent des hypothèses compatibles avec les fichiers ;
elles ne changent ni la règle ni le résultat négatif.

Explications (21 paires, deux annotateurs LLM) : préférences 4 / 4 / 13 chez chacun (8 / 8 / 26 sur
42 annotations), kappa pondéré 0,19 à 0,60 selon le critère, accord humain non mesuré (rapport
§ 8.5). Complément exploratoire sur `loc200` : sans mots vides, Acc@5 fichier 0,794 contre 0,744
pour BM25 v4 ; embeddings statiques moyens 0,51 à 0,52 (rapport § 5.7,
`eval/results/nlp_complement/rapport.md`).

**Fil rouge** (rapport § 10.0) : la capacité du modèle local est le facteur limitant (aucun des
88 candidats ne résout ; 2B à 5-6/39 contre 17/39 pour le 9B) ; la localisation (Acc@5 fichier
58/79) et la reproduction (22/79) fonctionnent en partie.
