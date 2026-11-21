# Pilote synthétique (étapes L0 à L4) et démo (K7)

> **Statut : pilote défectueux (décision du chef de projet, 21 novembre 2026).** 7 issues sur 15 sont
> incohérentes avec le code d'origine (générateur d'issues du benchmark synthétique). synth60 ne sert plus
> à régler l'agent et on n'y investit plus. Voir `docs/diagnostic_synth60.md`.

Ce document reprend, sans les embellir, les résultats et les limites du pilote synthétique.
Il complète `docs/avancement.md` (section 8).

## L0 — critères v2

Reproduction valide si l'assertion vient du test, ou si l'exception est levée dans du code hors
tests ; invalide si l'erreur vient du test lui-même. Juge des explications en mots entiers, mots
d'au moins 4 caractères. Détail et date : `tests/fixtures/toybugs/CRITERES.md` (section v2 datée,
v1 conservée).

## L1 — dépôts

Quatre bibliothèques pures Python, licence BSD-3 ou MIT, un venv local par dépôt, commits figés
dans `eval/synth/repos.json` :

| Dépôt | Licence | Suite |
|---|---|---|
| boltons | BSD-3-Clause | 620 passés, 1 ignoré (3,1 s) |
| more-itertools | MIT | 772 passés (24 s) |
| python-tabulate | MIT | 323 passés, 60 ignorés (3,5 s) |
| cachetools | MIT | 476 passés (1 s) |

toolz est écarté : un test échoue sans installation du paquet.

## L2 — générateur de mutants (résultat : N = 15, tous boltons)

**Protocole figé** : graine 42, mutations AST (comparaison, borne, garde_none, constante, bool,
return_anticipe), une mutation par fonction, critères : entre 1 et 5 tests en échec, issue sans nom
de la fonction ni du fichier muté. Quotas : 15 par dépôt, 10 par opérateur.

**Gel** : `eval/sets/synth60.txt`, **N = 15**, SHA-256
`bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e`.

Répartition par dépôt au gel : **boltons 15, more-itertools 0, python-tabulate 0, cachetools 0**.
Le gel n'atteint ni 60 ni le seuil de 30 : le pilote ne porte que sur boltons.

**Vérification des 15 cas (avec le classement actuel)** : 15/15 valides (`eval/synth/verify_cases.py`,
sortie dans `data/synth/verify_boltons.out`). Pour chaque cas, les échecs lus sont identiques à
`meta.json`, et au moins un test est exécuté.

### Erreurs trouvées et corrigées pendant L2 (à connaître pour lire les rejets)

1. **Sélection** : le tirage se faisait avant le filtre de couverture ; un site non couvert
   consommait la fonction. Corrigé : filtre avant tirage (`sample_sites(..., keep=...)`).
2. **Étendue de ligne** : une ligne d'expression sur plusieurs lignes n'est pas toujours enregistrée
   par coverage. Corrigé : test sur l'instruction englobante. Pour les cas restants, le site est
   exécuté à l'import, hors de toute fonction de test (valeurs par défaut, attributs de classe) :
   il n'a pas de test qui le couvre et n'est donc pas retenu.
3. **Zéro test exécuté lu comme « aucun échec »** : pour les identifiants de mixin, pytest exécute
   0 test. Corrigé : `classify_run` classe ces cas en `erreur_outillage`, et `refine_map` remplace
   les mixins par les identifiants réellement collectés.
4. **Sous-tests** (`SUBFAILED`, pytest-subtests) non lus comme échecs. Corrigé.
5. **Doctests** : `addopts` de python-tabulate ajoute `--doctest-modules`. Le filtre rapide ne les
   lance pas ; un « aucun échec » sur le sous-ensemble n'est donc plus conclusif, la suite complète
   tranche.

Réévaluation : les rejets « aucun échec » et « erreur d'outillage » de cachetools, more-itertools
et python-tabulate ont été relancés après correction (108 lignes au total dans le journal). Aucun
n'a produit un cas accepté. Les rejets de boltons, déjà à quota plein, ne changent rien.

### Temps moyen par site, à dépôt égal

| Dépôt | Avant (filtre par fichiers) | Après (filtre par fonctions, puis suite complète si pas d'échec) |
|---|---|---|
| more-itertools | 30,9 s (n = 106) | 31,5 s (n = 113) |
| boltons | 5,3 s (n = 377) | non relancé |
| python-tabulate | — | 4,8 s (n = 67) |
| cachetools | — | 2,3 s (n = 106) |

Lecture : le filtre par fonctions n'accélère pas à dépôt égal, car un sous-ensemble sans échec est
confirmé sur la suite complète. Le gain n'existe que pour les rejets « plus de 5 échecs ». Les
lignes « — » n'ont pas de référence avant : ces dépôts n'ont été mesurés qu'après le changement.

### Ce qui n'est pas dans le dépôt

`eval/synth/cases/` (copies de tests et patchs générés) n'est pas commité, comme prévu. Le journal
`eval/synth/build_log.jsonl` et le gel `eval/sets/synth60.txt` le sont. Les 15 cas se reconstruisent
depuis Git et les clones figés : `uv run python -m eval.synth.materialize boltons`.

**Régénération (N1, 21 novembre 2026).** `eval/synth/materialize.py` re-évalue chaque site accepté
du journal sur un clone propre, réécrit `cases/`, vérifie la liste contre `synth60.txt` (SHA-256
`bd55ec0b…231e`) et chaque cas contre son `meta.json`. Résultat : **15/15 cas valides**.

**Fins de ligne (réglage figé).** Le clone doit être en `core.autocrlf=true`, comme sur le poste
de la sélection. Ce réglage est dans `eval/synth/repos.json` (champ `checkout.autocrlf`), appliqué
au clone par `materialize.py` et indépendant de la configuration globale de la machine. Sans lui :
la ligne de base de boltons a 1 échec (`test_jsonutils::test_reverse_iter_lines`, fins de ligne
LF attendues en CRLF), et `boltons-001` produit 9 échecs au lieu de 5, donc il est rejeté. Mesures
faites le 21 novembre 2026 sur le même clone de boltons (`d31d821`) : LF, ligne de base 1 échec,
`boltons-001` 9 échecs ; CRLF (`autocrlf=true`), ligne de base 620 réussis / 0 échec, `boltons-001`
5 échecs (accepté).

## L3 — exécution de l'agent sur les 15 cas

**Passe 1 (invalide, archivée dans `eval/results/l3_run1_invalide/`)** : `llama-server` lancé avec
`-c 4096`. Les prompts de reproduction font 4 000 à 4 137 tokens ; avec 1 024 tokens de sortie, la
requête dépasse le contexte (HTTP 400). Les sorties tronquées (« EOF while parsing ») ont la même
cause. 9 cas sur 15 en erreur d'infrastructure ; ces résultats ne servent pas à conclure.

**Passe 2 (retenue)** : `llama-server -c 8192`, sortie limitée à 1 500 tokens (comme dans K7). Même
gel, même protocole, délai de 240 s par cas.

| Cas | Statut | Reproduit | Rang pipeline | Rang BM25 | Patch |
|---|---|---|---|---|---|
| boltons-001 | ok | oui | — | 19 | — |
| boltons-002 | timeout | — | — | — | — |
| boltons-003 | ok | non | — | — | — |
| boltons-004 | ok | oui | 2 | 4 | — |
| boltons-005 | timeout | — | — | — | — |
| boltons-006 | timeout | — | — | — | — |
| boltons-007 | timeout | — | — | — | — |
| boltons-008 | ok | oui | — | — | — |
| boltons-009 | timeout | — | — | — | — |
| boltons-010 | ok | oui | 4 | — | — |
| boltons-011 | timeout | — | — | — | — |
| boltons-012 | timeout | — | — | — | — |
| boltons-013 | ok | non | — | — | — |
| boltons-014 | ok | non | — | — | — |
| boltons-015 | ok | non | — | — | — |

## L4 — résultats (passe 2, N = 15, boltons)

Intervalles bootstrap à 95 % (10 000 rééchantillonnages, graine 42). Source : `eval/results/synth60.json`,
tableau : `eval/results/synth60.md`, script : `eval/synth/report_l4.py`.

- **Statuts** : 8 terminés, **7 timeouts** (240 s), 0 erreur.
- **Reproduction** : 4/8 = 50 % [IC95 12 % ; 88 %] (sur les 8 terminés).
- **Acc@1** : pipeline 0/4, BM25 0/4.
- **Acc@5** : pipeline 2/4 [0 % ; 100 %], BM25 1/4 [0 % ; 75 %]. McNemar exact p = 1,0.
- **Patch sélectionné** : 0/8. **Correction** : 0 (aucun cas avec patch).
- **Durée médiane** : 66,7 s par cas (les timeouts sont comptés à 240 s).

Exemples commentés (cas réellement exécutés) :

1. **boltons-004** (comparaison) : reproduit, rang pipeline 2 contre rang BM25 4 sur la fonction
   mutée. Le pipeline est meilleur ici, mais l'échantillon est trop petit pour le conclure.
2. **boltons-010** (bool) : reproduit, rang pipeline 4, BM25 non trouvé dans ses 20 premiers.
3. **boltons-003** (comparaison) : non reproduit, donc pas de localisation ; le pipeline s'arrête là
   sans patch.

## Limites écrites

- **N = 15**, tous boltons : les intervalles sont très larges (de 0 % à 100 % sur 4 cas).
- **Pas de patch validé** sur ce pilote : le taux de correction ne peut pas être mesuré.
- **7 timeouts sur 15** : le CPU (Qwen3.5-2B, 4 threads) est trop lent pour 240 s par cas.
- **Mutants simples** : une mutation par fonction, critères d'échec de 1 à 5 tests. Ce sont des
  bugs synthétiques, pas des bugs réels.
- **Pas de contrôle du biais de sélection** : les cas non retenus (plus de 5 échecs, issues rejetées)
  sont plus nombreux que ceux retenus. Le pilote n'est pas représentatif.
- **Aucun cas réutilisable pour l'entraînement** (règle du protocole) : ces 15 cas ne servent qu'à
  l'évaluation.
- **Un seul dépôt** : les conclusions ne valent pas pour les trois autres bibliothèques.

## K7 — démo et rejeu

- `scripts/demo_e2e.ps1` : le contexte indiqué dans le message d'aide passe à 8192, comme L3.
- **Rejeu hors ligne vérifié** : `scripts/demo_e2e.ps1 -Case bug_units_kib -Replay` termine en 42 s
  sans LLM (statut « terminé », candidat principal `pkg/sizes.py :: to_bytes`). Le journal de rejeu
  est le parcours complet `e2e_bug_units_kib_v4.jsonl` ; l'ancien journal par défaut, qui ne
  contenait que des échecs de reproduction, est conservé sous `e2e_bug_units_kib_echec_reproduce_run1.jsonl`.
- **Démo en direct** : non relancée dans cette session (le serveur a été relancé en 8192 pour L3,
  mais le parcours en direct n'a pas été rejoué).
