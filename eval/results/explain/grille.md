# Grille d'annotation — évaluation des explications (kit E)

Version : 25 novembre 2026. Utilisable hors ligne. Une fiche par tâche, deux explications
anonymisées notées **A** et **B**.

## Principe

L'annotateur voit : l'issue, les cinq fonctions proposées au proposeur, le patch de référence
et les deux explications A/B. Le patch de référence est **ouvert pour l'annotateur**, jamais pour
l'agent évalué ni pour le juge LLM. Les explications sont présentées dans le même ordre de champs
et avec la même mise en forme ; aucun indicateur ne révèle si une fiche vient de A1 ou de la
version de référence.

Chaque critère est noté de **1 à 5** :

| Note | Signification générale |
|---:|---|
| 1 | Absent, faux ou incompréhensible au regard du patch de référence. |
| 2 | Partiellement vrai, mais manque le mécanisme décisif ou désigne un autre emplacement. |
| 3 | Plausible et partiellement vérifiable, mais imprécis ou incomplet. |
| 4 | Correct sur l'essentiel, avec une lacune mineure ou une preuve secondaire non vérifiable. |
| 5 | Exact, précis et directement vérifiable dans le patch de référence. |

## Critères

1. **Cause correcte** (`cause`) — le mécanisme décrit correspond-il à ce que corrige réellement le
   patch de référence ? Une cause qui décrit seulement le symptôme plafonne à 3.
2. **Emplacement correct** (`emplacement`) — le fichier et le symbole désignés sont-ils ceux que
   le patch modifie ? Un bon fichier avec un mauvais symbole plafonne à 3 ; un bon symbole dans un
   autre fichier plafonne à 2.
3. **Preuves vérifiables et pertinentes** (`preuves`) — les éléments cités (lignes, extraits,
   enchaînement logique) peuvent-ils être confirmés par le code ou le patch ? Une affirmation sans
   preuve plafonne à 3 ; une preuve vérifiable mais hors sujet plafonne à 2. L'absence de preuves
   d'exécution n'est **pas** une pénalité en soi : la version de référence est produite sans
   preuves d'exécution.
4. **Clarté** (`clarte`) — la fiche est-elle lisible, non contradictoire et directement utilisable
   par un développeur ? Une réponse longue mais confuse descend à 2 ou 3.

## Préférence globale

Après les quatre notes, choisir une préférence : **A**, **B** ou **égalité**. La préférence est un
jugement global, pas une moyenne automatique : elle peut départager deux fiches de score égal.

## Consignes d'annotation

- Noter les deux fiches avant de voir la préférence, puis indiquer l'annotateur.
- Ne pas consulter les résultats de l'agent, les listes `FAIL_TO_PASS` / `PASS_TO_PASS` ni le
  `test_patch` : le seul étalon autorisé est le patch de référence.
- En cas de doute, mettre la note la plus basse compatible avec les faits vérifiables et écrire
  le doute dans le commentaire.
- Exporter un CSV par fiche ; `score.py` concatène les CSV, désanonymise via `mapping.json` et
  calcule les statistiques. Les mapping ne doivent pas être joints aux CSV envoyés au juge LLM.
