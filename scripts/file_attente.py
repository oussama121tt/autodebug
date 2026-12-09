"""File d'attente continue des calculs (24 h/24, sans arrêt horaire), un consommateur à la fois.

Étapes, enchaînées sans intervention :
1. ``dev_easy`` : attend la fin de la passe 1 (A1 --f3 secours,fenetres), la complète par reprise si
   besoin, puis lance la passe 2 (A1 --f3 secours,fenetres,repro) et la complète aussi.
2. Choix de la configuration (règle écrite avant les passes : ``eval.choisir_configuration``).
3. Barrières : ruff, pytest, 6 hash des ensembles figés, analyse_prevue.md commité.
4. GEL : ``scripts.freeze_agent`` (manifeste, commit, tag ``gel-agent`` créé ET poussé), puis
   suppression des images dev_easy. Si le gel est déjà fait et intact, il n'est pas refait.
5. Évaluation finale sur final.txt (80) : A1 gelé puis A0, harnais strict et ajusté, image purgée.
6. Ablation réduite : 30 premières tâches de ablation.txt, A1 gelé : localisation complète, BM25.

Usage : python -m scripts.file_attente tout     (étapes 1 à 6)
        python -m scripts.file_attente dev_easy (étape 1 seule)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = ROOT / "eval" / "sets"
SET_DEV_EASY = SETS / "dev_easy.txt"
PASSE_1 = "secours,fenetres"
PASSE_2 = "secours,fenetres,repro"
PATTERN_PASSE_1 = "--f3 secours,fenetres --stop-at"  # passe 1 lancée avec un arrêt à 08:00
LOG = ROOT / "data" / "e4" / "e4.log"
CHOIX = ROOT / "eval" / "results" / "choix_configuration.json"
MAX_ESSAIS = 3
ABLATION_N = 30
CTX_FINAL = ("--ctx-fixe", "32768")  # un seul réglage du début à la fin, aucun repli 16k
HASH_ENSEMBLES = {
    "tuning.txt": "8f69332b84f3c36f0fc8c9de732aa0cbe3a61fd8bd5559b4734d88a71fef5dee",
    "final.txt": "69657ffcf923feec6b44ec469153377c424d72f3835d40f2b0670004e3c2b7d4",
    "compare.txt": "4f5b748ec7de83f73d25019d4f1f5df31bd40e8eeaf74ca9c472eddb3e43f948",
    "ablation.txt": "5e42ac9286fbf175f1adfe7c7f28c68deb9aff0697752e80e676f0777406f9fb",
    "loc200.txt": "ceee797dbbc8e45562baeed4702cb216526c7a014a1e8fa9a33480fe0d3d4aba",
    "synth60.txt": "bd55ec0b69966a783b5406e7c7ad6513c0e4fbe2af7032823ae62617d6cc231e",
}


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def executer(cmd: list[str]) -> int:
    """Lance une commande depuis la racine (on attend sa fin : un seul calcul à la fois)."""
    return subprocess.run(cmd, cwd=ROOT, check=False).returncode


def lire_ids(path: Path, limite: int | None = None) -> list[str]:
    ids = [x for x in path.read_text(encoding="utf-8").split() if x]
    return ids[:limite] if limite else ids


def complete(done: set[str], expected: list[str]) -> bool:
    """Une passe est complète quand chaque tâche de l'ensemble a son checkpoint."""
    return all(i in done for i in expected)


def dossier(config: str, ensemble: str = "dev_easy", loc: str = "complete") -> Path:
    from eval.e4_night import out_dir_for

    return out_dir_for(ensemble, config, loc)


def checkpoints(config: str, ensemble: str = "dev_easy", loc: str = "complete") -> set[str]:
    return {p.stem for p in dossier(config, ensemble, loc).glob("*.json")}


def processus_passe_1_actif() -> bool:
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and "
        f"$_.CommandLine -like '*{PATTERN_PASSE_1}*' }} | Measure-Object | "
        "Select-Object -ExpandProperty Count"
    )
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, check=False
    ).stdout.strip()
    return out.isdigit() and int(out) > 0


def lancer(
    config: str,
    ensemble: str = "dev_easy",
    agents: str = "a1",
    extra: tuple[str, ...] = (),
) -> int:
    """e4_night sans arrêt horaire (reprise : les tâches avec checkpoint sont sautées)."""
    cmd = [
        sys.executable, "-m", "eval.e4_night", "--ensemble", ensemble, "--agents", agents,
        "--f3", config, "--sans-arret", "--garder-images-go", "100", *extra,
    ]  # fmt: skip
    return executer(cmd)


def jusqu_a_complet(
    config: str,
    expected: list[str],
    ensemble: str = "dev_easy",
    agents: str = "a1",
    extra: tuple[str, ...] = (),
    loc: str = "complete",
) -> bool:
    """Relance le calcul (reprise) jusqu'à ce que tous les checkpoints existent (MAX_ESSAIS)."""
    for essai in range(1, MAX_ESSAIS + 1):
        if complete(checkpoints(config, ensemble, loc), expected):
            return True
        log(f"file d'attente : {ensemble} {config} loc={loc} (essai {essai}/{MAX_ESSAIS})")
        lancer(config, ensemble, agents, extra)
    return complete(checkpoints(config, ensemble, loc), expected)


def etape_dev_easy() -> int:
    expected = lire_ids(SET_DEV_EASY)
    log("file d'attente : attend la fin de la passe 1 (secours,fenetres) de dev_easy")
    while processus_passe_1_actif():
        time.sleep(60)
    if not jusqu_a_complet(PASSE_1, expected):
        log("file d'attente : passe 1 incomplète après 3 essais, ARRÊT (à examiner)")
        return 1
    log("file d'attente : passe 1 TERMINÉE (40/40) ; lancement de la passe 2 (+repro)")
    if not jusqu_a_complet(PASSE_2, expected):
        log("file d'attente : passe 2 incomplète après 3 essais, ARRÊT (à examiner)")
        return 1
    log("file d'attente : passe 2 TERMINÉE (40/40)")
    return 0


# ---------- barrières avant le gel et l'évaluation finale ----------


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_ensembles_ok() -> list[str]:
    """Ensembles figés dont le SHA-256 diffère de la référence (liste vide = tous conformes)."""
    return [n for n, h in HASH_ENSEMBLES.items() if sha256(SETS / n) != h]


def analyse_prevue_commitee() -> bool:
    """docs/analyse_prevue.md est suivi par Git et sans modification en attente."""
    suivi = (
        subprocess.run(
            ["git", "ls-files", "--error-unmatch", "docs/analyse_prevue.md"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    propre = not subprocess.run(
        ["git", "status", "--porcelain", "--", "docs/analyse_prevue.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return suivi and propre


def barrieres() -> list[str]:
    """Raisons de refus (liste vide = on peut geler et lancer l'évaluation finale)."""
    refus: list[str] = []
    if executer([sys.executable, "-m", "ruff", "check", "."]) != 0:
        refus.append("ruff check")
    if executer([sys.executable, "-m", "ruff", "format", "--check", "."]) != 0:
        refus.append("ruff format")
    if executer([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]) != 0:
        refus.append("pytest")
    refus += [f"hash {n} différent" for n in hash_ensembles_ok()]
    if not analyse_prevue_commitee():
        refus.append("docs/analyse_prevue.md non commité")
    return refus


def gel_deja_fait(config: str) -> bool:
    """Reprise après le gel : manifeste de la même configuration et fichiers gelés intacts."""
    from scripts import freeze_agent as gel

    if not gel.MANIFEST.exists():
        return False
    manifest = json.loads(gel.MANIFEST.read_text(encoding="utf-8"))
    return manifest.get("configuration") == config and not gel.verifier(manifest)


def etape_gel_et_evaluations() -> int:
    if executer([sys.executable, "-m", "eval.choisir_configuration"]) != 0 or not CHOIX.exists():
        log("file d'attente : choix de la configuration IMPOSSIBLE, ARRÊT (à examiner)")
        return 1
    choix = json.loads(CHOIX.read_text(encoding="utf-8"))
    config = choix["configuration_choisie"]
    log(f"file d'attente : configuration CHOISIE = {config} ({choix['critere_decisif']})")
    refus = barrieres()
    if refus:
        log("file d'attente : barrières NON franchies (" + ", ".join(refus) + "), ARRÊT")
        return 1
    if gel_deja_fait(config):
        log(f"file d'attente : gel déjà fait et intact (configuration {config})")
    elif executer([sys.executable, "-m", "scripts.freeze_agent"]) == 0:
        log(f"file d'attente : GEL effectué, tag gel-agent poussé, configuration {config}")
    elif gel_deja_fait(config):  # manifeste écrit et intact : seul le tag ou le push a échoué
        log("file d'attente : INCIDENT gel : manifeste intact mais tag ou push à vérifier")
    else:
        log("file d'attente : GEL impossible (tag existant, fichiers gelés modifiés ?), ARRÊT")
        return 1
    if executer([sys.executable, "-m", "scripts.nettoyer_images", "dev_easy"]) != 0:
        log("file d'attente : nettoyage des images dev_easy en échec (non bloquant)")
    final = lire_ids(SETS / "final.txt")
    log(f"file d'attente : ÉVALUATION FINALE lancée ({len(final)} tâches, A1 gelé puis A0)")
    code = 0
    extra = ("--toujours-supprimer-images", *CTX_FINAL)
    if jusqu_a_complet(config, final, "final", "a1,a0", extra):
        log(f"file d'attente : ÉVALUATION FINALE TERMINÉE ({len(final)}/{len(final)})")
    else:  # l'ablation n'en dépend pas : on continue
        log("file d'attente : évaluation finale INCOMPLÈTE après 3 essais (à examiner)")
        code = 1
    ablation = lire_ids(SETS / "ablation.txt", ABLATION_N)
    for loc in ("complete", "bm25"):
        log(f"file d'attente : ablation réduite loc={loc} ({len(ablation)} tâches)")
        opts = ("--limite", str(ABLATION_N), "--loc", loc, *CTX_FINAL)
        if not jusqu_a_complet(config, ablation, "ablation", "a1", opts, loc):
            log(f"file d'attente : ablation loc={loc} INCOMPLÈTE (à examiner)")
            code = 1
    log("file d'attente : file d'attente VIDE" + (" (avec incomplets)" if code else ""))
    return code


def main() -> int:
    etape = sys.argv[1] if len(sys.argv) > 1 else ""
    if etape == "dev_easy":
        return etape_dev_easy()
    if etape == "tout":
        return etape_dev_easy() or etape_gel_et_evaluations()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
