"""T3' — évaluation du composant reproduction SEUL sur dev_easy.

Le prompt, le contexte, la contrainte d'API publique, le critère v2, les trois essais,
le retour d'erreur et le juge sont ceux de l'agent gelé : ils sont importés depuis
``autodebug`` en lecture seule, jamais recopiés ici. Le mode ``--dry-run`` n'utilise ni
GPU, ni Podman, ni llama-server : il joue deux dépôts jouets avec un faux client LLM.

Le jeu réel est ``dev_easy.txt`` moins les tâches à environnement invalide relevées par
``eval/results/validation_harnais.json`` (39 tâches). Aucun résultat de ``final`` n'est lu.
Les fichiers ``patch`` / ``test_patch`` / FAIL_TO_PASS / PASS_TO_PASS ne sont jamais
transmis au composant reproduction : seul ``autodebug.task_spec.agent_view`` est utilisé.

Usage :
    python -m eval.t3_eval --dry-run
    python -m eval.t3_eval --model 2b --base-url http://127.0.0.1:8080
    python -m eval.t3_eval --model 2b-lora --base-url http://127.0.0.1:8081
    python -m eval.t3_eval --model 9b --base-url http://127.0.0.1:8082

Sortie : ``data/t3_eval/<modele>/resultats.jsonl`` (une ligne JSON par tâche, reprise
automatique : une tâche déjà présente est sautée sauf ``--force``).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from autodebug.llm import LLMClient, LLMConfig, LLMError, load_prompt
from autodebug.pipeline import RealSteps
from autodebug.schemas import ReproJudge
from autodebug.task_spec import agent_view

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "t3_eval"
VALIDATION = ROOT / "eval" / "results" / "validation_harnais.json"
DEV_EASY = ROOT / "eval" / "sets" / "dev_easy.txt"
TOYBUGS = ROOT / "tests" / "fixtures" / "toybugs"

# Valeurs du champ ``model`` envoyé à llama-server. Le serveur doit être lancé avec
# ces alias (pour ``2b-lora`` : llama-server -m <Q4_K_M> --lora <adapter GGUF> ...).
MODEL_ALIASES = {
    "2b": "qwen3.5-2b",
    "2b-lora": "qwen3.5-2b-lora",
    "9b": "qwen3.5-9b",
}
# Seul le drapeau « repro » modifie le prompt de reproduction de RealSteps
# (``_context_for_llm``) ; c'est le prompt utilisé pour construire les exemples T3'.
F3 = "repro"
CRITERE = "v2"

# Tests jouets renvoyés par le faux client : ils échouent pour la bonne raison sur le
# code bogué (assertion pour pagination, AttributeError hors tests pour users).
FAUX_TESTS: dict[str, dict[str, str]] = {
    "bug_pagination": {
        "file": "tests/test_repro_pagination.py",
        "code": (
            "from pkg.pagination import paginate\n"
            "\n"
            "\n"
            "def test_dernier_element_manquant():\n"
            "    assert paginate(list(range(10)), 5, 1) == [0, 1, 2, 3, 4]\n"
        ),
    },
    "bug_none_name": {
        "file": "tests/test_repro_sans_nom.py",
        "code": (
            "from pkg.users import display_label\n"
            "\n"
            "\n"
            "def test_fiche_sans_nom():\n"
            "    assert display_label({'email': 'b@x'}) == ' <b@x>'\n"
        ),
    },
}


class FauxClient:
    """Client LLM local de test : mêmes appels ``generate`` que ``LLMClient``."""

    def __init__(self, responses: dict[str, dict[str, str]]) -> None:
        self.responses = responses
        self.prompts: list[dict[str, str]] = []

    def generate(
        self,
        node: str,
        model: type[Any],
        variables: dict[str, str] | None = None,
        *,
        temperature: float | None = None,
    ) -> Any:
        prompt = load_prompt(node, variables)
        self.prompts.append({"node": node, "prompt": prompt})
        if node == "reproduce":
            return model.model_validate(self.responses["reproduce"])
        if node == "judge_repro":
            return ReproJudge(coherent=True, raison="faux client : échec cohérent avec l'issue")
        raise LLMError(f"nœud inattendu pour le faux client : {node}")


def _deja_faits(chemin: Path, force: bool) -> set[str]:
    if force or not chemin.is_file():
        return set()
    faits: set[str] = set()
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if not ligne.strip():
            continue
        try:
            enreg = json.loads(ligne)
        except ValueError:
            continue
        if isinstance(enreg, dict) and isinstance(enreg.get("instance_id"), str):
            faits.add(enreg["instance_id"])
    return faits


def _ecrire(chemin: Path, enreg: dict[str, Any]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a", encoding="utf-8", newline="\n") as sortie:
        sortie.write(json.dumps(enreg, ensure_ascii=False) + "\n")


def _enregistrement_base(iid: str, modele: str, source: str) -> dict[str, Any]:
    return {
        "instance_id": iid,
        "modele": modele,
        "source": source,
        "critere": CRITERE,
        "f3": F3,
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def _capture(steps: RealSteps, llm: Any) -> dict[str, Any]:
    """Ce que le harnais conserve : aucun patch, aucune liste de tests de référence."""
    return {
        "essais": steps.repro_tries,
        "fichier": steps.repro_file,
        "code": steps.repro_code,
        "journal": list(steps.events),
        "prompts": getattr(llm, "prompts", None),
        "timings": {k: dict(v) for k, v in vars(steps.timings).items()},
    }


def _un_jouet(nom: str, chemin: Path) -> dict[str, Any]:
    dossier = TOYBUGS / nom
    issue_path = dossier / "issue.md"
    if not issue_path.is_file():
        issue_path = dossier / "issue.txt"
    enreg = _enregistrement_base(nom, "faux-client", "toybugs")
    debut = time.perf_counter()
    llm = FauxClient({"reproduce": FAUX_TESTS[nom]})
    steps = RealSteps(dossier / "repo", llm, f3=F3)
    try:
        steps.index(str(dossier / "repo"))
        issue = issue_path.read_text(encoding="utf-8")
        resultat = steps.reproduce(
            {"issue_text": issue, "repo_path": str(dossier / "repo")}
        )
        enreg.update(
            ok=bool(resultat.ok),
            detail=resultat.detail,
            **_capture(steps, llm),
        )
    except Exception as exc:  # un jouet ne doit jamais faire tomber la passe complète
        enreg.update(ok=False, detail=f"{type(exc).__name__}: {exc}")
    enreg["duree_s"] = round(time.perf_counter() - debut, 3)
    _ecrire(chemin, enreg)
    return enreg


def dry_run(force: bool) -> int:
    chemin = DATA / "dryrun" / "resultats.jsonl"
    faits = _deja_faits(chemin, force)
    for nom in FAUX_TESTS:
        if nom in faits:
            print(f"T3' dry-run : {nom} déjàfait, sauté", flush=True)
            continue
        enreg = _un_jouet(nom, chemin)
        print(f"T3' dry-run : {nom} -> {'OK' if enreg['ok'] else 'ECHEC'}", flush=True)
    print(f"T3' dry-run : {chemin}", flush=True)
    return 0


def taches_dev_easy() -> list[str]:
    """40 identifiants figés moins les environnements invalides : 39 tâches."""
    lignes = DEV_EASY.read_text(encoding="utf-8").splitlines()
    ids = [ligne.strip() for ligne in lignes if ligne.strip()]
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    valides = {
        iid for iid, rec in validation["taches"].items() if not rec.get("env_invalide")
    }
    retenues = [iid for iid in ids if iid in valides]
    if len(retenues) != 39:
        raise RuntimeError(f"dev_easy : {len(retenues)} tâches valides attendues, 39 requises")
    return retenues


def _slug(iid: str) -> str:
    import re

    return re.sub(r"[^a-z0-9-]", "-", iid.lower())[:50]


def _une_tache(
    iid: str,
    *,
    modele: str,
    alias: str,
    base_url: str,
    dossier_sortie: Path,
    tmp: Path,
) -> dict[str, Any]:
    """Reproduction seule, dans le conteneur de la tâche, avec le prompt gelé."""
    import docker
    from eval.swe_harness import load_task

    from autodebug.podman_task import TaskContainer, copy_repo_to_host

    enreg = _enregistrement_base(iid, modele, "swe_rebench/dev_easy")
    enreg.update(alias=alias, base_url=base_url)
    debut = time.perf_counter()
    destination = dossier_sortie / "_src" / iid
    client = None
    conteneur = None
    try:
        tache = load_task(iid)
        vue = agent_view(tache)  # seul passage autorisé vers le composant reproduction
        image = f"{vue['docker_image']}:latest"
        client = docker.DockerClient(base_url="npipe:////./pipe/docker_engine", timeout=3600)
        conteneur = TaskContainer(
            image,
            client,
            tache["install_config"],
            requirements=tache.get("requirements"),
            name=f"t3-{_slug(iid)}",
        )
        conteneur.install()
        copy_repo_to_host(image, client, destination)
        llm = LLMClient(LLMConfig(base_url=base_url, model=alias, temperature=0.0), log_path=None)
        steps = RealSteps(destination, llm, f3=F3, sandbox_factory=conteneur.factory)
        steps.index(str(destination))
        resultat = steps.reproduce(
            {
                "issue_text": vue["problem_statement"],
                "repo_path": str(destination),
            }
        )
        enreg.update(ok=bool(resultat.ok), detail=resultat.detail, **_capture(steps, llm))
    except Exception as exc:
        enreg.update(ok=False, detail=f"{type(exc).__name__}: {str(exc)[:500]}")
    finally:
        if conteneur is not None:
            with contextlib.suppress(Exception):
                conteneur.close()
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()
        shutil.rmtree(destination, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    enreg["duree_s"] = round(time.perf_counter() - debut, 3)
    return enreg


def run_dev_easy(
    *,
    modele: str,
    alias: str,
    base_url: str,
    dossier_sortie: Path,
    force: bool,
    limite: int,
) -> int:
    chemin = dossier_sortie / "resultats.jsonl"
    faits = _deja_faits(chemin, force)
    taches = taches_dev_easy()
    if limite:
        taches = taches[:limite]
    print(f"T3' évaluation : {modele}, {len(taches)} tâches, {len(faits)} déjà faites", flush=True)
    for iid in taches:
        if iid in faits:
            print(f"T3' : {iid} déjà fait, sauté", flush=True)
            continue
        tmp = Path(tempfile.mkdtemp(prefix="t3eval_", dir=ROOT / "data"))
        enreg = _une_tache(
            iid,
            modele=modele,
            alias=alias,
            base_url=base_url,
            dossier_sortie=dossier_sortie,
            tmp=tmp,
        )
        _ecrire(chemin, enreg)
        faits.add(iid)
        print(f"T3' : {iid} -> {'OK' if enreg['ok'] else 'ECHEC'}", flush=True)
    print(f"T3' évaluation terminée : {chemin}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("--dry-run", action="store_true", help="2 toybugs, faux client LLM")
    parseur.add_argument("--model", choices=sorted(MODEL_ALIASES), default="2b")
    parseur.add_argument("--base-url", default="http://127.0.0.1:8080")
    parseur.add_argument("--model-name", default=None, help="alias HTTP, repli selon --model")
    parseur.add_argument("--out-dir", default=None, type=Path)
    parseur.add_argument("--force", action="store_true", help="refaire les tâches déjà présentes")
    parseur.add_argument("--limite", type=int, default=0, help="bornes les tâches (diagnostic)")
    args = parseur.parse_args(argv)
    if args.dry_run:
        return dry_run(args.force)
    dossier = args.out_dir or DATA / args.model
    return run_dev_easy(
        modele=args.model,
        alias=args.model_name or MODEL_ALIASES[args.model],
        base_url=args.base_url,
        dossier_sortie=dossier,
        force=args.force,
        limite=args.limite,
    )


if __name__ == "__main__":
    sys.exit(main())
