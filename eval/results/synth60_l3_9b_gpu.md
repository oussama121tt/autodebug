# L4 : pilote synthétique (boltons, 15 cas figés)

- Cas figés : 15 ; statuts : {'ok': 15, 'timeout': 0, 'erreur': 0, 'non_lance': 0}
- Reproduction : 7/15 = 47% [IC95 20% ; 73%]
- Acc@1 pipeline : 0/7 = 0% [IC95 0% ; 0%]
- Acc@1 BM25 : 0/7 = 0% [IC95 0% ; 0%]
- Acc@5 pipeline : 1/7 = 14% [IC95 0% ; 43%]
- Acc@5 BM25 : 1/7 = 14% [IC95 0% ; 43%]
- McNemar Acc@5 (pipeline contre BM25) : p = 1.0
- Patch sélectionné : 0/15 = 0% [IC95 0% ; 0%]
- Correction parmi les cas avec patch : n/a
- Patchs retenus : 0 ; vérifiés par reproduction : n/a
- Patchs NON VÉRIFIÉS par reproduction (comptés à part) : n/a
- Correction si vérifié : n/a ; si NON VÉRIFIÉ : n/a
- Durée médiane par cas : 9.8 s

| cas | statut | reproduit | rang pipeline | rang BM25 | patch | statut du patch | correction | opérateur |
|---|---|---|---|---|---|---|---|---|
| boltons-001 | ok | True | None | 19 | None | aucun patch | False | comparaison |
| boltons-002 | ok | False | None | None | None | aucun patch | False | constante |
| boltons-003 | ok | True | None | None | None | aucun patch | False | comparaison |
| boltons-004 | ok | True | 4 | 4 | None | aucun patch | False | comparaison |
| boltons-005 | ok | False | None | None | None | aucun patch | False | comparaison |
| boltons-006 | ok | True | None | 6 | None | aucun patch | False | constante |
| boltons-007 | ok | True | None | 17 | None | aucun patch | False | constante |
| boltons-008 | ok | False | None | None | None | aucun patch | False | constante |
| boltons-009 | ok | False | None | None | None | aucun patch | False | comparaison |
| boltons-010 | ok | False | None | None | None | aucun patch | False | bool |
| boltons-011 | ok | False | None | None | None | aucun patch | False | comparaison |
| boltons-012 | ok | True | None | 11 | None | aucun patch | False | comparaison |
| boltons-013 | ok | True | None | None | None | aucun patch | False | borne |
| boltons-014 | ok | False | None | None | None | aucun patch | False | return_anticipe |
| boltons-015 | ok | False | None | None | None | aucun patch | False | constante |

Limite : pilote de N cas, majoritairement un seul dépôt : intervalles larges.
