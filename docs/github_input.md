# Entrée dépôt : dossier local ou lien GitHub public

Cette branche ajoute **une étape d'entrée**, avant le pipeline. Elle vit dans
`src/autodebug_entree/`, **hors du périmètre gelé** (`prompts/` et `src/autodebug/`).
Aucun nœud de l'agent ni aucun prompt n'est modifié : `git diff gel-agent -- <fichiers du
manifeste>` est vide. Dans les deux cas, le pipeline reçoit un **dossier local existant**
et continue exactement comme avant.

## Deux entrées au choix

### (a) Dossier local

Comportement historique inchangé : l'utilisateur donne un chemin de dossier et une
description du bug. `resolve_repo(path=...)` vérifie que le dossier existe. S'il a déjà un
`.git`, il est transmis tel quel à `run_case(..., repo=...)`. S'il n'en a pas, la couche
d'entrée le **copie** dans `data/inputs/<nom>/`, puis crée le dépôt Git et le commit initial
**sur cette copie** : le dossier de l'utilisateur reste strictement inchangé (contenu et absence
de `.git` vérifiés par test). Voir « Historique local ».

### (b) Lien GitHub public

L'utilisateur donne une URL et, dans les deux cas, la description du bug :

```
https://github.com/<propriétaire>/<dépôt>
```

- `.git` final et `/` final acceptés ;
- `--ref` / champ « Branche, tag ou commit » facultatif ;
- clone superficiel : `git clone --depth 1 --no-tags` ; avec une référence, branche ou
  tag d'abord, puis repli par `git fetch --depth 1` pour une empreinte de commit ;
- dépôt cloné dans `data/inputs/<propriétaire>-<dépôt>/` (ou un suffixe `-2`, `-3`… si
  le nom existe déjà) ;
- limite de 500 Mo sur le contenu cloné, historique distant exclu ; au-delà, le clone est
  refusé et supprimé ;
- en cas d'échec (URL invalide, référence introuvable, clone interrompu, taille excessive),
  aucun dossier partiel n'est laissé ;
- aucun jeton, mot de passe, identifiant, port, requête ou fragment n'est accepté dans
  l'URL ; aucun secret n'est ajouté à l'environnement Git. Les dépôts privés ne sont pas
  supportés.

Le clone est une **étape d'entrée** : aucune information du dépôt n'est envoyée à un
service externe, aucun prompt n'est changé, et l'analyse rejoint le pipeline local.

## Historique local : pourquoi un `git init`

Le bac à sable **local** (`autodebug.sandbox.LocalSandbox`) copie le dépôt et utilise des
instantanés par empreinte : il n'a pas besoin de git. La validation locale
(`repair.validate_patch`) applique des éditions SEARCH/REPLACE, pas `git apply`.

Le bac à sable **Podman**, lui, en a besoin : `PodmanSandbox.apply_patch` utilise
`git apply`, et `reset()` / `podman_task._Lease` utilisent `git checkout -- .` et
`git clean -fd` pour appliquer les patchs et remettre le dépôt à zéro entre candidats.
`copy_repo_to_host` retire volontairement `.git` pour l'indexation seulement.

La couche d'entrée garantit donc un dépôt git minimal dans les deux cas :

- après le clone, l'historique du dépôt distant est remplacé par `git init` + un commit
  initial `import initial` (aucune histoire, aucun secret, aucun `remote`) ;
- pour un dossier local sans `.git`, le dossier est copié dans `data/inputs/<nom>/` et le même
  commit initial est créé sur la copie ; l'original n'est jamais modifié ;
- un dossier local qui possède déjà un `.git` n'est ni copié ni réécrit.

Les nœuds de l'agent et les prompts restent intacts.

## Interface

La commande `autodebug-entree ui` (ou `python -m autodebug_entree.cli ui`) lance le serveur
historique avec `create_app` remplacé par la couche d'entrée. « Nouvelle analyse » propose
trois modes : « Bug jouet » (comportement d'origine), « Dossier local » et « Lien GitHub ».
Le sélecteur n'affiche que les champs utiles :

- `Dossier local` : champ chemin + description du bug ;
- `Lien GitHub` : champ URL + référence facultative + description du bug.

Le template et les fichiers CSS/JS de ces champs sont dans `src/autodebug_entree/ui/` ;
aucun fichier gelé n'est touché. Le clone GitHub est exécuté hors de la boucle
événementielle FastAPI. Une fois terminé, `EntryRunManager.start_repo` démarre exactement le
même `run_case` que pour un dossier local. Le mode jouet n'appelle ni le résolveur ni le
clone.

## Ligne de commande

```bash
# option (a) : dossier local existant
.venv/Scripts/python.exe -m autodebug_entree.cli run --repo-path C:\chemin\vers\depot --issue "description du bug"

# option (b) : dépôt public GitHub, branche par défaut
.venv/Scripts/python.exe -m autodebug_entree.cli run --repo-url https://github.com/proprietaire/depot --issue "description du bug"

# option (b) avec branche, tag ou commit
.venv/Scripts/python.exe -m autodebug_entree.cli run --repo-url https://github.com/proprietaire/depot --ref main --issue "description du bug"

# sans LLM : rejeu d'un journal, ou sortie vers un rapport Markdown
.venv/Scripts/python.exe -m autodebug_entree.cli run --repo-path . --issue "bug" --replay journal.jsonl --out rapport.md
```

`--repo-path` et `--repo-url` sont mutuellement exclusifs et obligatoires. `--ref` n'a de
sens qu'avec `--repo-url`. Les commandes historiques (`index`, `search`, `e2e`,
`--version`) sont déléguées à `autodebug.cli` sans modification. Le script installable
`autodebug-entree` pointe sur la même couche.

## Environnement : ce qui est réutilisé, ce qui est supporté

Aucune dépendance Python ni image Podman supplémentaire n'est introduite. Le clone et le
commit initial utilisent le `git` déjà présent sur la machine. L'analyse réutilise la
logique existante :

- mêmes dépendances du projet ;
- même image Podman de la tâche, même installation (`packages`, `pip_packages`, `install`) ;
- mêmes étapes de reproduction, localisation, explication, génération et validation.

Un dépôt GitHub arbitraire **n'est pas garanti fonctionnel** : l'environnement fourni
correspond aux projets Python déjà pris en charge par le harnais. Un dépôt peut exiger
des dépendances absentes, une version de Python incompatible, des paquets système (`apt`)
qui ne sont pas installés, des extensions compilées, des sous-modules ou des fichiers
de configuration absents. Le clone réussit dans ces cas, mais l'analyse peut échouer
dans les étapes d'installation ou de test. C'est une limite documentée, pas un nouveau
support d'environnement.

**Supporté** : dépôt public GitHub HTTPS, clone superficiel <= 500 Mo, référence
branche/tag/commit simple, dépôt Python dont l'installation et les tests tiennent dans
l'image existante.

**Non supporté** : URL HTTP/SSH/GitLab, dépôt privé ou authentifié, jeton ou identifiant
dans l'URL, sous-modules, histoire complète, dépôt > 500 Mo, référence contenant des
espaces ou des options Git, et dépôt nécessitant un environnement système différent.

## Tests

Les tests unitaires n'utilisent ni réseau, ni Podman, ni LLM : le clone est injecté
(`clone_fn`, `git_fn`), le client/pipelines sont de faux objets, et `git init` est local.
Ils couvrent la validation d'URL et de référence, le clone superficiel, la limite de
taille, le nettoyage, le commit initial, la copie d'un dossier local sans `.git` (hash de tous
les fichiers et absence de `.git` comparés avant/après), les deux entrées dans l'interface et
la CLI, la non-régression du mode jouet, et un faux client qui applique un patch puis remet
à zéro sur la copie de travail. Un seul vrai clone public minuscule peut être fait manuellement
en fin de travail, puis le dossier cloné est supprimé.
