# L4 : pilote synthétique (boltons, 15 cas figés)

- Cas figés : 15 ; statuts : {'ok': 8, 'timeout': 7, 'erreur': 0, 'non_lance': 0}
- Reproduction : 4/8 = 50% [IC95 12% ; 88%]
- Acc@1 pipeline : 0/4 = 0% [IC95 0% ; 0%]
- Acc@1 BM25 : 0/4 = 0% [IC95 0% ; 0%]
- Acc@5 pipeline : 2/4 = 50% [IC95 0% ; 100%]
- Acc@5 BM25 : 1/4 = 25% [IC95 0% ; 75%]
- McNemar Acc@5 (pipeline contre BM25) : p = 1.0
- Patch sélectionné : 0/8 = 0% [IC95 0% ; 0%]
- Correction parmi les cas avec patch : n/a
- Patchs retenus : 0 ; vérifiés par reproduction : n/a
- Patchs NON VÉRIFIÉS par reproduction (comptés à part) : n/a
- Correction si vérifié : n/a ; si NON VÉRIFIÉ : n/a
- Durée médiane par cas : 66.7 s

| cas | statut | reproduit | rang pipeline | rang BM25 | patch | statut du patch | correction | opérateur |
|---|---|---|---|---|---|---|---|---|
| boltons-001 | ok | True | None | 19 | None | aucun patch | False | comparaison |
| boltons-002 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-003 | ok | False | None | None | None | aucun patch | False | comparaison |
| boltons-004 | ok | True | 2 | 4 | None | aucun patch | False | comparaison |
| boltons-005 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-006 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-007 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-008 | ok | True | None | None | None | aucun patch | False | constante |
| boltons-009 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-010 | ok | True | 4 | None | None | aucun patch | False | bool |
| boltons-011 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-012 | timeout | None | None | None | None | aucun patch | None | None |
| boltons-013 | ok | False | None | None | None | aucun patch | False | borne |
| boltons-014 | ok | False | None | None | None | aucun patch | False | return_anticipe |
| boltons-015 | ok | False | None | None | None | aucun patch | False | constante |

Limite : pilote de N cas, majoritairement un seul dépôt : intervalles larges.
