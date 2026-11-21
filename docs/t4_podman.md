# T4 : bac à sable Podman sur deux tâches réelles (tuning.txt)

Date : 21 novembre 2026. Script : `eval/t4_podman_check.py`. Bac à sable : `src/autodebug/sandbox_podman.py`
(même interface que `LocalSandbox` : `run`, `write`, `read`, `apply`, `reset(keep)`, `close`).

## Critère et résultat

Sur deux tâches de `eval/sets/tuning.txt` (images SWE-rebench, dépôt dans `/testbed`) : les tests
FAIL_TO_PASS échouent avant le patch de référence et passent après. **Critère atteint sur les deux tâches.**

| Tâche | Avant patch | Après patch | Après `reset` | Verdict |
|---|---|---|---|---|
| construct__construct-1040 | 1 échec (`failed: 1`) | 1 réussi | test absent (rc 4), `git status` vide | OK |
| scottwernervt__favicon-17 | 1 échec (`failed: 1`) | 1 réussi | test absent (rc 4), `git status` vide | OK |

Vérifications complémentaires (dans chaque conteneur) :
- `HEAD` = `base_commit` de la tâche : oui pour les deux.
- Réseau coupé : la résolution DNS de `pypi.org` échoue (code 2) : oui pour les deux.
- Les deux images ont été supprimées à la fin du script (`image supprimee`).

## Mesures

**Pull (images annoncées à 1,26 et 1,25 Go compressés ; décompressées, 3,7 Go chacune en local)**

| Série | construct-1040 | favicon-17 | Remarque |
|---|---|---|---|
| Rootless, premier pull | 743,3 s | 336,6 s | stockage rootless |
| Rootful, premier pull | 417,4 s | 413,7 s | après passage en rootful (voir ci-dessous) |
| Rootful, pull du run final | 431,7 s | 327,6 s | pull refait pour le débogage |

Les temps varient d'un pull à l'autre (réseau), d'où la série de trois : une seule mesure ne suffit pas.

**Conteneur et tests (run final)**

| Mesure | construct-1040 | favicon-17 |
|---|---|---|
| Création du conteneur | 0,04 s | 0,08 s |
| Démarrage | 0,06 s | 0,09 s |
| Exécution des tests FAIL_TO_PASS, avant patch | 2,71 s | 1,69 s |
| Exécution, après patch | 1,67 s | 1,14 s |
| Mémoire du conteneur (après exécution) | 11 Mo | 6 Mo |

La mémoire est relevée après les tests, quand les processus pytest sont terminés : ce n'est pas un pic.

**RAM hôte, llama-server 9B lancé en parallèle (GPU, environ 3 Go de RAM)**

| Moment | construct-1040 | favicon-17 |
|---|---|---|
| RAM libre, début de tâche | 1 450 Mo | 657 Mo |
| RAM libre, fin de tâche | 1 001 Mo | 822 Mo |

La RAM libre est basse pendant les deux tâches (657 à 1 450 Mo sur 16 Go) : le conteneur et le 9B se partagent
la machine. Le temps de tests reste faible, mais la marge de RAM est mince pour une exécution en série de plusieurs
tâches avec le 9B chargé.

## Problèmes rencontrés et corrigés

1. **`mem_limit` refusé en rootless.** Le démarrage du conteneur échouait avec
   `crun: open memory.max: No such file or directory`. Cause : en mode rootless, la VM Podman n'a pas de
   gestionnaire systemd utilisateur ; le contrôleur `memory` n'est pas délégué à la session. Correction :
   `podman machine set --rootful` (la machine a redémarré). Ce réglage change le stockage : les images
   pullées en rootless n'étaient plus visibles, d'où le second pull. Réversible avec `podman machine set --rootless`.
2. **Écriture du diff hors du dépôt.** `apply_patch` refusait d'écrire `/tmp/_autodebug.diff` (restriction au
   dépôt). Correction : écriture absolue explicite, réservée aux fichiers temporaires.
3. **Module non importable (favicon-17).** `ModuleNotFoundError: No module named 'favicon'` : le dépôt est en
   disposition `src/`, et le paquet n'est pas installé dans l'image (la réinstallation demande le réseau, coupé).
   Correction : `PYTHONPATH=.:src` pour chaque exécution de tests. Ce n'est pas une modification du dépôt.
4. **Décompte pytest faux.** Le résumé est dans stdout, pas dans la fin de sortie combinée (stderr contient les
   avertissements). Correction : décompte sur stdout.
5. **Critère de reset mal formulé.** Après `reset`, le patch de tests est retiré, donc le test est absent (rc 4).
   Le critère attend désormais « test absent et dépôt propre », et non « échec ».

## Limites

- Deux tâches seulement, comme demandé. Pas de statistique sur le taux de réussite des conteneurs.
- Les images SWE-rebench sont de 3,7 Go décompressées : l'annonce de taille de 1,26 Go était la taille compressée.
- Le conteneur n'installe pas le paquet (réseau coupé) : `PYTHONPATH` suffit pour ces deux tâches, mais une
  tâche avec dépendances compilées pourrait exiger une étape d'installation hors réseau.
- Les images sont supprimées après l'essai ; le prochain essai demandera un nouveau pull (environ 7 minutes par image).
