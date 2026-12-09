## T3' — reproduction seule sur dev_easy

Critère v2 de l'agent gelé, 3 essais au plus, température 0, juge 9B pour les trois (en seconde passe). Taux = tests validés par v2 **et** le juge / tâches communes.

| Modèle | Tâches | Passent v2 (avant juge) | Réussites | Taux | IC 95 % (Wilson) |
|---|---:|---:|---:|---:|---|
| 2B base | 39 | 15 | 6 | 0,1538 | [0,0725 ; 0,2973] |
| 2B + LoRA | 39 | 8 | 5 | 0,1282 | [0,0560 ; 0,2671] |
| 9B (référence) | 39 | 24 | 17 | 0,4359 | [0,2930 ; 0,5902] |

McNemar exact bilatéral, 2B base contre 2B + LoRA, sur les tâches appariées :

- paires appariées : **39** ;
- base réussi / LoRA échoué : **3** ;
- base échoué / LoRA réussi : **2** ;
- p exact bilatéral : **1,0000**.

Règle écrite avant mesure : succès si 2B + LoRA > 2B de base (McNemar rapporté) ; la comparaison avec le 9B est descriptive.
