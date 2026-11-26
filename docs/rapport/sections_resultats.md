# Sections résultats — final (à insérer dans le rapport)

Sources lues sur `origin/f-agent` (pointe `0c5b766`). Aucun chiffre n'est calculé ici : les intervalles de confiance Wilson sont **recopiés** des sources ; aucun n'est marqué « à calculer » car tous étaient déjà publiés. Aucune nouvelle mesure, aucune figure générée.

| Code | Fichier source (sur `origin/f-agent`) | Commit |
|---|---|---|
| `[F]` | `eval/results/final.md` | `bd72e5bbe9db5aec7ea23193aad8405e273b2a73` |
| `[R]` | `docs/REPRISE.md` | `4f789623710455523ef027933068b91cff45051f` |
| `[P]` | `docs/analyse_prevue.md` (§ 6, écarts au protocole) | `bb8d2bdc9ea9f08d309a3587dbd14d7c8bc335e1` |
| `[C]` | `eval/results/diagnostic_final/candidats.json` | `588bbc77d0d6f7723de43c35df35a275c6cd8c0c` |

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
- **Tests déjà en échec non retirés** : **non vérifié**. Aucun décompte, aucun fichier source vérifié : cette réserve est consignée telle quelle, sans chiffre et sans conclusion.
- **Ablation arrêtée** : l'ablation réduite (30 tâches, localisation complète puis BM25 seul) est lancée le 26/11 à 01:48 et arrêtée vers 01:55 ; **0 tâche terminée**, aucun résultat compté. Écart signalé au protocole (§ 6). Motif : le temps, et l'absence de résolution de A1 sur le final (0/79), qui rendait aucun effet mesurable attendu sur les résolutions. À la place, la comparaison de localisation A1 / BM25 seul est rapportée sur les 79 tâches valides du final ; elle ne mesure pas l'effet de la localisation sur le reste du pipeline. `[P] [R] [F]`

## 3. Discussion du résultat négatif

### Ce qui marche

- La **localisation** reste au niveau de BM25 seul, sans le dépasser : Acc@5 fichier 58/79 contre 57/79, Acc@5 fonction 37/79 contre 34/79. `[F]`
- La **reproduction** aboutit sur 22/79 tâches (28 % [19 ; 39 %]) `[F]`, sur des bugs réels récents (SWE-rebench et SWE-bench-Live) avec un modèle local 9B, sans API distante. `[R]`

### Où le pipeline perd les bugs — hypothèses, pas de conclusion

- **Sélection** : 88 candidats produits (62 distincts), aucun retenu. `[R] [C]` Hypothèse non vérifiée : les critères de sélection pourraient être trop stricts, ou les candidats pourraient ne pas passer reproduction + régression. Aucune mesure ne départage ces pistes.
- **Génération** : les causes enregistrées sont patch faux 16, test faux 15, non reproduit 42, localisation ratée 6. `[F]` Hypothèse non vérifiée : la génération de test et de patch pourrait être le point de perte ; ces catégories ne prouvent pas un mécanisme.
- **Tests déjà en échec non retirés** : non vérifié (§ 2). Hypothèse non vérifiée : une régression polluée pourrait faire rejeter des patchs corrects. Aucune conclusion.

Ces trois pistes sont des **hypothèses** ; aucune n'est confirmée, aucune n'est hiérarchisée.

### Comparaison prudente avec A0

A0 résout 3/79 (4 %, Wilson 95 % : 1 ; 11 %) contre A1 0/79 (0 %, 0 ; 5 %), McNemar exact p = 0,25. `[F]` Les intervalles sont larges et 41 exécutions de A0 sont tronquées par le contexte 32k `[R]` : la comparaison est à sensibilité limitée des deux côtés. Elle ne permet pas de conclure à une supériorité de l'un ou l'autre système.

### Anti-contamination

Les tâches ont été choisies postérieurement au modèle (consigne du chef de projet) : elles sont donc plus difficiles. C'est une contrainte de protocole, pas une mesure ; aucun chiffre n'en est déduit ici. L'ensemble `final.txt` est figé (SHA-256 `69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4`). `[R]`

## 4. Suite attendue

[À COMPLÉTER — diagnostic]

[À COMPLÉTER — T3']
