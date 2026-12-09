# Plan de soutenance — autodebug

Version : 9 décembre 2026 (première version le 25 novembre). Plan court en 11 diapositives,
environ 12 minutes plus 5 minutes de démo et 5 minutes de questions ; la version longue, en
20 diapositives, est [`diapos_brouillon.md`](diapos_brouillon.md). Les passes sont terminées : les
chiffres viennent du [rapport](rapport.md), avec leur section. L'ablation n'a pas été mesurée
(0 tâche terminée, § 6.2).

Règle de mise en forme : une idée par diapositive, un message clé en une phrase, au plus un tableau
ou une figure. Les figures citées existent dans `docs/ui/` ou sont à reconstruire depuis les JSON
du rapport ; reconstruire plutôt que recoller un tableau illisible.

---

### Diapositive 1 — Titre

**Message clé** : un agent de débogage Python qui reproduit, localise, explique et répare, entièrement
en local, avec une évaluation pré-enregistrée sur de vrais dépôts.

**Figures / supports** : bandeau sobre ; sous-titre « 100 % local — GPU 8 Go — Podman rootful » ;
référence au [`rapport.md`](rapport.md) en bas de slide.

**Démo** : aucune, l'introduction sert à annoncer la démonstration de la diapositive 11.

---

### Diapositive 2 — Problème et question de recherche

**Message clé** : peut-on obtenir un diagnostic et un patch exploitables sur un bug réel sans
envoyer le code dans le cloud, tout en restant mesurable ?

**Figures / supports** : schéma minimal « issue + dépôt → agent local → diagnostic + patch » à
produire ; trois puces : coût/confidentialité du cloud, reproductibilité des environnements,
nécessité d'un étalon avant/après. Voir le § 1 du rapport.

**Démo** : aucune.

---

### Diapositive 3 — Architecture du pipeline

**Message clé** : chaque étape est séparée et journalisée, ce qui rend les échecs attribuables.

**Figures / supports** : schéma des six étapes (ingestion, indexation, reproduction, localisation,
explication, génération/validation de patch) ; capture [`docs/ui/analyse-direct-clair.png`](../ui/analyse-direct-clair.png)
pour montrer le journal en direct. Voir le § 3 du rapport.

**Démo** : montrer le journal d'une analyse en cours et pointer l'étape où l'erreur est détectée.

---

### Diapositive 4 — Configuration gelée et reproductibilité

**Message clé** : modèle, prompts, graines et ensembles sont figés avant la lecture des résultats.

**Figures / supports** : tableau des huit ensembles avec leurs SHA-256 abrégés (§ 2 du rapport) ;
une ligne sur le tag `gel-agent` confirmé sur `origin` avant l'étiquetage. Pas de capture d'écran.

**Démo** : aucune ; c'est la diapositive « protocole ».

---

### Diapositive 5 — Harnais SWE et validité des environnements

**Message clé** : un résultat n'est interprétable que si la référence passe et le patch vide échoue.

**Figures / supports** : tableau du contrôle à trois tâches (référence 3/3, vide 0/3) et des causes
d'exclusion d'environnement (§ 5 du rapport). Schéma « contrôle → exclusion → mesure », à produire.

**Démo** : montrer un JSON de résultat `dev_easy` avec `env_strict_valide` et la raison
d'invalidité ; ne pas ouvrir les résultats de `final`.

---

### Diapositive 6 — Localisation BM25 sur 400 paires minées

**Message clé** : la localisation est mesurée à grande échelle (399 paires), et exclure les tests du
corpus BM25 ne change pas le résultat.

**Figures / supports** : graphique en barres Acc@1 / Acc@5 / MRR pour v1 et v4, avec IC 95 %, à
reconstruire depuis [`eval/results/loc_pairs/loc_pairs.md`](../../eval/results/loc_pairs/loc_pairs.md) ;
deuxième barre groupée par tranche de fichiers `.py` modifiés (1 / 2–5 / 6 et plus). Voir le § 5.1
du rapport. Chiffres L : Acc@1 0,5915, Acc@5 0,8221, MRR 0,6914 en v1 ; McNemar p = 1,0000.

**Complément exploratoire (§ 5.7)** : sur `loc200`, retirer les mots vides fait passer l'Acc@5
fichier de 0,744 à 0,794 ; Porter et lemmes ne changent presque rien ; Word2Vec, FastText et GloVe
en moyenne TF-IDF restent à 0,51-0,52. C'est la trace des semaines 2 et 3 du cours.

**Démo** : aucune ; une phrase sur la paire exclue (dépôt introuvable) pour montrer que les
exclusions sont documentées.

---

### Diapositive 7 — Étiquetage T et analyse pré-enregistrée

**Message clé** : 140 étiquettes figées avant toute lecture des résultats, avec un plan d'analyse
fixé à l'avance.

**Figures / supports** : camembert nature (bug / fonctionnalité) et barres d'étendue (1 ligne,
1 fonction, plusieurs fonctions, plusieurs fichiers) à reconstruire depuis
[`eval/labels/labels.jsonl`](../../eval/labels/labels.jsonl) ; rappel « accord inter-passes et
accord humain : non mesurés ». Voir le § 6 du rapport.

**Démo** : aucune. Prévoir une phrase sur l'écart au protocole LLM initial (une passe manuelle,
pas de `llama-server`).

---

### Diapositive 8 — Explications : comparaison en aveugle

**Message clé** : la qualité d'une explication se juge contre le patch de référence, sans savoir si
la fiche vient de l'agent ou de la version de référence.

**Figures / supports** : schéma du flux A/B anonymisé (graine 42, mapping séparé) ; capture de la
feuille [`eval/explain_eval/annoter.html`](../../eval/explain_eval/annoter.html) à générer au moment
de la soutenance ; grille résumée en quatre critères + préférence globale. Voir le § 7 du rapport.

**Démo** : ouvrir une fiche d'annotation locale, noter les quatre critères, exporter le CSV, puis
montrer que le mapping n'est pas inclus dans la page. Utiliser une fiche de test, jamais une
étiquette T ni un résultat de run.

---

### Diapositive 9 — Résultats de l'agent : résultat négatif

**Message clé** : A1 résout **0/79**, A0 **3/79** (McNemar p = 0,25) ; T3' **5/39** contre **6/39**
(p = 1,0000), analyse exploratoire de l'échec publiée ; explications sur **21 paires**, préférences
4 / 4 / 13 chez chacun des deux annotateurs LLM, accord inter-annotateurs kappa 0,19 à 0,60,
Wilcoxon non informatif ; accord humain non mesuré.

**Figures / supports** : tableaux 6.1 et 6.3 du rapport, `fig_resultats_final` ; aucune estimation,
aucun chiffre provisoire. Voir les § 6.1, 6.3, 7 et 8.5 du rapport.

**Démo** : aucune.

---

### Diapositive 10 — Menaces à la validité

**Message clé** : les conclusions sont bornées par les effectifs, le biais temporel des paires et
l'étiquetage à une seule passe.

**Figures / supports** : une matrice « menace / impact / mitigation » en trois colonnes, à produire
depuis le § 8 du rapport : effectifs `final` et ablation, 392 paires sur 400 datées de novembre
2026, environnements invalides, étiquettes non relues, anti-fuite testée mais non prouvée.

**Démo** : aucune.

---

### Diapositive 11 — Démonstration et conclusion

**Message clé** : montrer le système bout en bout sur un cas contrôlé, puis rester explicite sur ce
qui reste non mesuré.

**Figures / supports** : captures [`docs/ui/nouvelle-clair.png`](../ui/nouvelle-clair.png) et
[`docs/ui/rapport-clair.png`](../ui/rapport-clair.png) en ouverture et en fermeture ; enfin une slide
de synthèse en trois puces : harnais valide, localisation mesurée à grande échelle, explications
évaluables en aveugle. Fil rouge (§ 10.0) : la **capacité du modèle local** est le facteur
limitant (aucun des 88 candidats ne résout ; 2B à 5-6/39 contre 17/39 pour le 9B) ; la
**localisation** (Acc@5 fichier 58/79) et la **reproduction** (22/79) fonctionnent en partie.
Dernière vue : le tableau « correspondance avec le programme du cours » (§ 1.1), de S1 à S7.

**Démo** : prévue, ~5 minutes, sur une tâche jouet ou `dev_easy` à environnement valide :
(1) lancer l'analyse depuis l'UI, (2) montrer reproduction et top-5 de localisation, (3) ouvrir la
fiche RootCause et le patch proposé, (4) ouvrir une feuille du kit E et exporter un CSV. Le LLM local
doit être démarré par l'opérateur avant la séance ; aucune exécution GPU ni Podman n'est faite dans
le cadre de la préparation de ce plan. Ne pas utiliser `final`, ne pas communiquer les étiquettes T.

---

## Déroulé de la démonstration (à préparer le jour J)

| Temps | Action | Ce que l'on doit voir |
|---:|---|---|
| 0:00–0:45 | Lancer une analyse sur un jouet | issue ingérée, indexation, journal en direct |
| 0:45–1:45 | Reproduction et localisation | test de reproduction, top-5 des fonctions |
| 1:45–2:45 | Explication et patch | fiche RootCause lisible, patch proposé |
| 2:45–3:45 | Feuille d'annotation E | deux fiches anonymisées, export CSV |
| 3:45–5:00 | Questions rapides | mapping absent des exports, non mesuré explicite |

## À faire avant la soutenance

1. Vérifier une dernière fois les chiffres des § 6.1 à 8.5 du rapport et leur source.
2. Facultatif : faire annoter les 21 paires par un humain ; l'accord humain est aujourd'hui
   « non mesuré » et aucune case ne reste à compléter.
3. Vérifier que les captures UI sont à jour et qu'aucun mapping d'anonymisation n'est projeté.
4. Ne jamais insérer de valeur intermédiaire de `dev_easy` comme si elle venait de `final`.
