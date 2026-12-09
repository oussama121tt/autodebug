"""T3' — évaluation du composant reproduction SEUL sur dev_easy, en deux passes.

Seul le modèle qui **écrit** le test change (2B de base, 2B + LoRA, 9B). Le juge « échoue pour la
bonne raison » est **toujours le 9B**, pour les trois conditions. Deux serveurs ne tiennent pas en
VRAM, d'où deux passes :

1. ``generer`` : le modèle évalué écrit le test (3 essais au plus), exécuté dans le conteneur de la
   tâche ; tout est gardé (tests, sorties pytest, prompts). Contrainte d'API publique, critère v2
   et retour d'erreur sont ceux de l'agent gelé (``RealSteps.reproduce``, importé, jamais recopié).
   Le jugement est différé : le premier test qui passe le critère v2 est retenu.
2. ``juger`` : le 9B seul juge chaque test retenu, avec le prompt, les variables et les réglages du
   juge de l'agent. Un rejet du juge est un échec : il n'y a pas de nouvel essai après le juge
   (écart écrit dans docs/analyse_prevue.md § 6).

Mêmes paramètres pour les trois modèles : température 0, 3 essais, contexte 32768, 1500 tokens de
sortie, ``enable_thinking: false``, mêmes options de llama-server. Le serveur est lancé et arrêté
par ce script (jamais un autre processus). Les trois modèles passent tâche par tâche, pour ne
télécharger chaque image qu'une fois ; l'image est retirée ensuite.

Seul ``autodebug.task_spec.agent_view`` atteint le modèle (ni patch, ni tests de référence).

Usage :
    python -m eval.t3_eval --dry-run
    python -m eval.t3_eval generer            # passe 1 (--modeles 2b,2b-lora,9b)
    python -m eval.t3_eval juger              # passe 2
    python -m eval.t3_stats

Sorties : ``data/t3_eval/<modele>/generations.jsonl`` puis ``resultats.jsonl`` (reprise : une tâche
déjà présente est sautée).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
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
SOURCE = "swe_rebench/dev_easy"

MODELES = ("2b", "2b-lora", "9b")
# Base et LoRA : mêmes poids d'origine, même conversion, même quantification (Q4_K_M).
GGUF = {
    "2b": ROOT / "training" / "out_t3" / "qwen3.5-2b-base-q4_k_m.gguf",
    "2b-lora": ROOT / "training" / "out_t3" / "qwen3.5-2b-t3-q4_k_m.gguf",
    "9b": ROOT / "data" / "llm" / "Qwen3.5-9B-Q4_K_M.gguf",
}
JUGE = "9b"
CTX = 32768
MAX_TOKENS = 1500  # réglage de l'agent A1 (eval/e4_night.py)
PORT = 8080
URL = f"http://127.0.0.1:{PORT}"
SERVEUR = ROOT / "data" / "tools" / "llama-cpp" / "llama-server.exe"
FIN_SANS_REFLEXION = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
# Contexte de reproduction « repro » : celui des exemples d'entraînement T3' (l'agent gelé, en
# configuration secours,fenetres, ne l'active pas : écart écrit dans analyse_prevue.md).
F3 = "repro"
MEM_LIMIT = "3g"
# Seuil réglable (analyse_prevue.md § 6, 09/12/2026 : disque sous 150 Go, arrêt à 50 Go).
DISQUE_MIN_GO = float(os.environ.get("T3_DISQUE_MIN_GO", "150"))


class ErreurInfra(RuntimeError):
    """Panne hors du modèle (image, conteneur, serveur) : jamais comptée comme un échec."""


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


class EtapesSansJuge(RealSteps):
    """``RealSteps`` de l'agent gelé, jugement différé à la passe 2.

    ``a_juger`` garde exactement les variables que l'agent aurait données au juge (même coupe de
    la sortie ; vérifié par test contre ``RealSteps._judge_repro``).
    """

    a_juger: dict[str, str] | None = None

    def _judge_repro(self, issue: str, code: str, output: str) -> ReproJudge:
        self.a_juger = {"issue": issue, "test": code, "sortie": output[-1200:]}
        return ReproJudge(coherent=True, raison="jugement différé (passe 2)")


# ---------------------------------------------------------------- fichiers


def lire_jsonl(chemin: Path) -> dict[str, dict[str, Any]]:
    """Dernier enregistrement par tâche."""
    enregs: dict[str, dict[str, Any]] = {}
    if not chemin.is_file():
        return enregs
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(ligne)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("instance_id"), str):
            enregs[rec["instance_id"]] = rec
    return enregs


def _ecrire(chemin: Path, enreg: dict[str, Any]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a", encoding="utf-8", newline="\n") as sortie:
        sortie.write(json.dumps(enreg, ensure_ascii=False, default=str) + "\n")


def taches_dev_easy() -> list[str]:
    """40 identifiants figés moins les environnements invalides : 39 tâches."""
    lignes = DEV_EASY.read_text(encoding="utf-8").splitlines()
    ids = [ligne.strip() for ligne in lignes if ligne.strip()]
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    valides = {iid for iid, rec in validation["taches"].items() if not rec.get("env_invalide")}
    retenues = [iid for iid in ids if iid in valides]
    if len(retenues) != 39:
        raise RuntimeError(f"dev_easy : {len(retenues)} tâches valides attendues, 39 requises")
    return retenues


# ---------------------------------------------------------------- serveur


def _http(chemin: str, corps: dict[str, Any] | None = None, delai: float = 10) -> dict[str, Any]:
    req = urllib.request.Request(
        URL + chemin,
        data=None if corps is None else json.dumps(corps).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.loads(r.read().decode("utf-8"))


def serveur_repond() -> bool:
    try:
        return _http("/health").get("status") == "ok"
    except (OSError, ValueError, urllib.error.URLError):
        return False


class Serveur:
    """Un llama-server à la fois, lancé et arrêté par nous ; mêmes options pour tous."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen[bytes] | None = None

    def demarrer(self, modele: str) -> None:
        gguf = GGUF[modele]
        if not gguf.is_file():
            raise SystemExit(f"GGUF absent pour {modele} : {gguf}")
        if serveur_repond():
            raise SystemExit(f"un serveur répond déjà sur le port {PORT} : ARRÊT (non touché)")
        DATA.mkdir(parents=True, exist_ok=True)
        journal = (DATA / f"llama_{modele}.log").open("w", encoding="utf-8")
        args = [str(SERVEUR), "-m", str(gguf), "-c", str(CTX), "-ngl", "99", "--flash-attn", "on"]
        args += ["-ctk", "q8_0", "-ctv", "q8_0", "--port", str(PORT), "--host", "127.0.0.1"]
        self.proc = subprocess.Popen(args, stdout=journal, stderr=subprocess.STDOUT)
        for _ in range(120):
            time.sleep(2)
            if self.proc.poll() is not None:
                raise ErreurInfra(f"llama-server ({modele}) s'est arrêté au démarrage")
            if serveur_repond():
                self.verifier(modele)
                return
        self.arreter()
        raise ErreurInfra(f"llama-server ({modele}) ne répond pas")

    def verifier(self, modele: str) -> None:
        """Le bon fichier, le bon contexte, le même mode sans réflexion."""
        props = _http("/props")
        servi = Path(props["model_path"]).name
        ctx = int(props["default_generation_settings"]["n_ctx"])
        rendu = _http(
            "/apply-template",
            {
                "messages": [{"role": "user", "content": "x"}],
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )["prompt"]
        if (
            servi != GGUF[modele].name
            or ctx != CTX
            or not rendu.endswith("x<|im_end|>\n" + FIN_SANS_REFLEXION)
        ):
            self.arreter()
            raise SystemExit(f"serveur non conforme ({servi}, ctx {ctx}, {rendu[-60:]!r}) : ARRÊT")

    def arreter(self) -> None:
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=60)
            self.proc = None
            time.sleep(3)


# ---------------------------------------------------------------- passe 1


def generation(
    iid: str,
    modele: str,
    source: str,
    steps: EtapesSansJuge,
    issue: str,
    depot: Path,
    tentatives: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reproduction de l'agent (jugement différé) ; rassemble tout ce qu'il faut garder."""
    debut = time.perf_counter()
    steps.index(str(depot))
    resultat = steps.reproduce({"issue_text": issue, "repo_path": str(depot)})
    return {
        "instance_id": iid,
        "modele": modele,
        "source": source,
        "f3": F3,
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "v2_ok": bool(resultat.ok),
        "detail": resultat.detail,
        "a_juger": steps.a_juger if resultat.ok else None,
        "essais": steps.repro_tries,
        "tentatives": tentatives,
        "fichier": steps.repro_file,
        "journal": list(steps.events),
        "duree_s": round(time.perf_counter() - debut, 1),
    }


def _capteur(tentatives: list[dict[str, Any]]) -> Callable[..., None]:
    def emettre(kind: str, **champs: Any) -> None:
        if kind == "repro_attempt":
            tentatives.append(champs)

    return emettre


def _slug(iid: str) -> str:
    import re

    return re.sub(r"[^a-z0-9-]", "-", iid.lower())[:50]


def tache_modele(iid: str, modele: str, tache: dict[str, Any], client: Any) -> dict[str, Any]:
    """Une tâche, un modèle, un conteneur neuf (même préparation que A1 dans le final)."""
    from autodebug.podman_task import TaskContainer, copy_repo_to_host

    vue = agent_view(tache)  # seul passage autorisé vers le composant reproduction
    image = f"{vue['docker_image']}:latest"
    depot = DATA / "_src" / iid
    shutil.rmtree(depot, ignore_errors=True)
    copy_repo_to_host(image, client, depot)
    conteneur = TaskContainer(
        image,
        client,
        tache["install_config"],
        requirements=tache.get("requirements"),
        mem_limit=MEM_LIMIT,
        name=f"t3-{_slug(iid)}",
    )
    try:
        rc = conteneur.install(extra_pip=("coverage",))
        llm = LLMClient(
            LLMConfig(base_url=URL, model=modele, temperature=0.0, max_tokens=MAX_TOKENS),
            log_path=DATA / modele / "llm.jsonl",
        )
        tentatives: list[dict[str, Any]] = []
        steps = EtapesSansJuge(
            depot, llm, f3=F3, sandbox_factory=conteneur.factory, emitter=_capteur(tentatives)
        )
        enreg = generation(iid, modele, SOURCE, steps, vue["problem_statement"], depot, tentatives)
        if not serveur_repond():
            raise ErreurInfra("llama-server ne répond plus après la génération")
        enreg["install_rc"] = rc
        return enreg
    finally:
        with contextlib.suppress(Exception):
            conteneur.close()
        shutil.rmtree(depot, ignore_errors=True)


def generer(modeles: list[str], limite: int) -> int:
    import docker
    from eval.swe_harness import load_task

    from autodebug.sandbox_podman import PIPE, pull_image

    absents = [str(GGUF[m]) for m in modeles if not GGUF[m].is_file()]
    if absents:
        raise SystemExit(f"GGUF absents : {absents}")
    taches = taches_dev_easy()
    if limite:
        taches = taches[:limite]
    serveur = Serveur()
    for n, iid in enumerate(taches, start=1):
        a_faire = [m for m in modeles if iid not in lire_jsonl(DATA / m / "generations.jsonl")]
        if not a_faire:
            continue
        libre = shutil.disk_usage(ROOT.anchor).free / 1e9
        if libre < DISQUE_MIN_GO:
            print(f"GARDE-FOU DISQUE : {libre:.1f} Go libres, arrêt avant {iid}", flush=True)
            return 1
        image, erreur = None, ""
        try:
            tache = load_task(iid)
            image = f"{tache['docker_image']}:latest"
            try:
                pull_image(tache["docker_image"])
            except Exception as exc:  # image indisponible : infrastructure, pour les trois
                erreur = f"{type(exc).__name__}: {str(exc)[:300]}"
            for modele in a_faire:
                enreg, infra = None, erreur
                for _ in range(0 if erreur else 2):  # une seule nouvelle tentative
                    client = None
                    try:
                        serveur.demarrer(modele)
                        # Client neuf à chaque essai : Podman ferme une connexion restée inactive
                        # pendant la génération précédente (ConnectionError, 26/11).
                        client = docker.DockerClient(base_url=PIPE, timeout=3600)
                        enreg = tache_modele(iid, modele, tache, client)
                        break
                    except Exception as exc:
                        infra = f"{type(exc).__name__}: {str(exc)[:300]}"
                    finally:
                        serveur.arreter()
                        if client is not None:
                            with contextlib.suppress(Exception):
                                client.close()
                if enreg is None:
                    enreg = {"instance_id": iid, "modele": modele, "source": SOURCE, "infra": infra}
                _ecrire(DATA / modele / "generations.jsonl", enreg)
                etat = "erreur d'infrastructure" if "infra" in enreg else f"v2={enreg['v2_ok']}"
                print(f"[{n}/{len(taches)}] {iid} {modele} : {etat}", flush=True)
        finally:
            if image is not None:
                with contextlib.suppress(Exception):
                    menage = docker.DockerClient(base_url=PIPE, timeout=3600)
                    menage.images.remove(image, force=True)
                    menage.close()
    print("passe 1 terminée", flush=True)
    return 0


# ---------------------------------------------------------------- passe 2


def juger_un(enreg: dict[str, Any], llm: Any, sain: Callable[[], bool]) -> dict[str, Any]:
    """Verdict final d'une génération ; ``llm`` est le juge (9B)."""
    base = {k: enreg.get(k) for k in ("instance_id", "modele", "source")}
    if "infra" in enreg:
        return {**base, "infra": enreg["infra"]}
    base.update(v2_ok=enreg["v2_ok"], essais=len(enreg.get("essais") or []))
    if not enreg["a_juger"]:
        return {**base, "ok": False, "juge": None, "detail": enreg["detail"]}
    try:
        verdict = llm.generate("judge_repro", ReproJudge, enreg["a_juger"])
    except LLMError as exc:
        if not sain():
            raise ErreurInfra(f"juge injoignable : {str(exc)[:200]}") from exc
        # comme l'agent : un juge sans réponse valide rejette le test
        return {**base, "ok": False, "juge": "juge indisponible", "detail": str(exc)[:200]}
    return {**base, "ok": verdict.coherent, "juge": verdict.raison, "detail": enreg["detail"]}


def juger(modeles: list[str]) -> int:
    serveur = Serveur()
    serveur.demarrer(JUGE)
    try:
        llm = LLMClient(
            LLMConfig(base_url=URL, model=JUGE, temperature=0.0, max_tokens=MAX_TOKENS),
            log_path=DATA / "juge" / "llm.jsonl",
        )
        for modele in modeles:
            faits = lire_jsonl(DATA / modele / "resultats.jsonl")
            for iid, enreg in lire_jsonl(DATA / modele / "generations.jsonl").items():
                if iid in faits:
                    continue
                verdict = juger_un(enreg, llm, serveur_repond)
                _ecrire(DATA / modele / "resultats.jsonl", verdict)
                print(f"{modele} {iid} : ok={verdict.get('ok', 'infra')}", flush=True)
    finally:
        serveur.arreter()
    print("passe 2 terminée", flush=True)
    return 0


# ---------------------------------------------------------------- essai à blanc


def dry_run() -> int:
    """Deux dépôts jouets, faux client, bac à sable local : ni GPU, ni Podman, ni llama-server."""
    chemin = DATA / "dryrun"
    shutil.rmtree(chemin, ignore_errors=True)
    for nom, faux in FAUX_TESTS.items():
        dossier = TOYBUGS / nom
        issue = dossier / "issue.md"
        if not issue.is_file():
            issue = dossier / "issue.txt"
        llm = FauxClient({"reproduce": faux})
        tentatives: list[dict[str, Any]] = []
        steps = EtapesSansJuge(dossier / "repo", llm, f3=F3, emitter=_capteur(tentatives))
        enreg = generation(
            nom,
            "faux-client",
            "toybugs",
            steps,
            issue.read_text(encoding="utf-8"),
            dossier / "repo",
            tentatives,
        )
        _ecrire(chemin / "generations.jsonl", enreg)
        verdict = juger_un(enreg, llm, lambda: True)
        _ecrire(chemin / "resultats.jsonl", verdict)
        print(f"T3' dry-run : {nom} -> v2={enreg['v2_ok']} ok={verdict['ok']}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("passe", nargs="?", choices=("generer", "juger"))
    parseur.add_argument("--dry-run", action="store_true", help="2 toybugs, faux client LLM")
    parseur.add_argument("--modeles", default=",".join(MODELES))
    parseur.add_argument("--limite", type=int, default=0, help="borne les tâches (diagnostic)")
    args = parseur.parse_args(argv)
    if args.dry_run:
        return dry_run()
    modeles = args.modeles.split(",")
    if not args.passe or any(m not in MODELES for m in modeles):
        parseur.error("passe (generer | juger) et --modeles parmi " + ", ".join(MODELES))
    return generer(modeles, args.limite) if args.passe == "generer" else juger(modeles)


if __name__ == "__main__":
    sys.exit(main())
