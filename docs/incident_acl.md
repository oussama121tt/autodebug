# Incident : ACL DENY sur les données synthétiques (21 novembre 2026)

## Symptôme

`eval.synth.materialize boltons` a échoué avec `PermissionError [WinError 5] Accès refusé` pendant la
suppression de `C:\dev\autodebug-data\synth\cases\boltons-001\oracle\hidden`. Le même blocage a
empêché `verify_cases` de supprimer `synth\work\...`. Pendant l'échec, `boltons-001` a perdu son fichier de
test caché : le dossier `oracle\hidden` est resté vide.

## Diagnostic (sortie relevée avant retrait)

Propriétaire de `synth` et de `cases` : `LAPTOP-H9082DMB\toumi`.

| Dossier | Créé | Modifié (au relevé) |
|---|---|---|
| `C:\dev\autodebug-data\synth` | 21/11/2026 12:23:26 | 21/11/2026 13:18:52 (échec de materialize) |
| `C:\dev\autodebug-data\synth\cases` | 21/11/2026 12:35:47 | 21/11/2026 12:36:31 |

Entrées ACL, identiques sur `synth` et `cases` :

```
Tout le monde                  Deny   DeleteSubdirectoriesAndFiles   hérité=True
AUTORITE NT\Système            Allow  FullControl                    hérité=True
BUILTIN\Administrateurs        Allow  FullControl                    hérité=True
LAPTOP-H9082DMB\toumi          Allow  FullControl                    hérité=True
```

`icacls` :

```
C:\dev\autodebug-data\synth              Tout le monde:(I)(CI)(DENY)(DC)
C:\dev\autodebug-data\synth\cases        Tout le monde:(I)(CI)(DENY)(DC)
```

Le DENY n'est pas présent sur `C:\dev` ni sur `C:\dev\autodebug-data` (parents directs). Il est marqué
« hérité », sans que le parent le porte aujourd'hui : il s'agit d'une copie d'héritage conservée au
déplacement de `data\synth` depuis le dépôt.

## Origine

Non identifiée. Aucun script du dépôt ne lance `icacls`, `chmod` ou `SetAccessControl` (recherche dans
`src/`, `eval/`, `scripts/`, `tests/`, `docs/`). Le DENY était présent sur `synth` avant la régénération
de la session de reprise. Le chef de projet indique ne pas l'avoir posé.

## Réparation

1. Retrait du DENY `Tout le monde` (SID `S-1-1-0`) sur `synth` et `cases`, avec `/T` : `icacls <dossier> /remove:d *S-1-1-0 /T`.
2. Suppression de `synth` : données régénérables (clones, venvs, cas). Régénération prévue par `materialize.py`.
3. Déplacement de `autodebug-data` vers le dépôt (`data\`), puis `icacls data /reset /T` pour que les
   droits hérités du dossier parent s'appliquent à tout le contenu.

## Règle pour la suite

Aucun script ne doit poser de DENY sur les données générées. Si un blocage de suppression réapparaît, le
relever avec `icacls` et l'inscrire ici avant toute modification.

## Résolution (21 novembre 2026, même session)

- **Fait** : retrait du DENY `Tout le monde` (`S-1-1-0`) sur `C:\dev\autodebug-data\synth` et `cases`, avec
  `icacls /remove:d *S-1-1-0 /T` (5 113 fichiers traités). Puis suppression de `synth\` (régénérable).
- **Régénéré** : `eval.synth.materialize boltons` : 15/15 cas, liste conforme à `synth60.txt`
  (SHA-256 `bd55ec0b…231e`). `eval.synth.verify_cases boltons` : 15/15 OK.
- **Données déplacées** dans `autodebug\data\` (renommage). `icacls data /reset /T` appliqué (390 fichiers).
- **Reste, non modifié** : un DENY `Tout le monde (DC)` est présent sur le dossier parent
  `C:\Users\toumi\OneDrive` (et sur `OneDrive\Bureau`, `OneDrive\Bureau\autodebug`). Il est hérité par `data\`.
  Les créations et suppressions de fichiers dans `data\` ont été testées : elles fonctionnent. Ce DENY est
  posé en dehors du projet ; son retrait relève de l'utilisateur.
- **Non supprimé** : `C:\dev`, vide, mais la suppression est bloquée par une protection de l'environnement
  (« chemin système protégé »). À supprimer à la main si besoin.

## Origine probable (ajout, 21 novembre 2026)

La protection « deny delete » est très probablement celle que OneDrive pose sur sa racine
(`C:\Users\toumi\OneDrive`, entrée `Tout le monde : Deny DC`, héritée par tous les sous-dossiers).
Le dossier `data\synth` a été créé sous le dépôt, lui-même sous OneDrive ; le déplacement par renommage
(`mv`) conserve l'ACL, donc l'entrée héritée a suivi les données vers `C:\dev\autodebug-data`, puis
vers `autodebug\data`. Ce DENY n'a pas été posé par le dépôt ni par ce travail.

Décision du chef de projet : le DENY sur `C:\Users\toumi\OneDrive` est la protection normale de
OneDrive, il n'est pas touché. Le dossier `C:\dev` est supprimé par le chef de projet.
