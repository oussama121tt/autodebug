"""E1 : harnais d'évaluation de type SWE-bench, piloté par la spécification de chaque tâche.

Spécification (jeu de données SWE-rebench, champ ``install_config``), appliquée comme le harnais
officiel (SWE-bench-fork, ``make_eval_script_list_py``) aux images préconstruites :
  - ``packages`` / ``pip_packages`` / ``requirements`` / ``pre_install`` servent à CONSTRUIRE
    l'image ; ils ne sont pas rejoués ici ;
  - ``install`` : seule étape rejouée, une fois, réseau ouvert ; son échec n'arrête pas les tests
    (le script officiel n'a pas ``set -e``), la validité est jugée par le contrôle référence/vide ;
  - ``test_cmd`` : commande de test, suivie des fichiers de tests modifiés par ``test_patch``
    (fichiers de données et fichiers supprimés exclus) ;
  - ``log_parser`` = parse_log_pytest : statut de chaque test d'après le résumé ``-rA``,
    lu comme le harnais officiel (identifiant exact, XFAIL compté comme réussi).

« Résolu » = patch de l'agent appliqué, puis test_patch, tous les FAIL_TO_PASS passent ET
tous les PASS_TO_PASS passent.

Garde-fou anti-fuite : ``agent_view`` ne renvoie à l'agent que les champs autorisés. Les champs
``patch``, ``test_patch``, FAIL_TO_PASS, PASS_TO_PASS (et leurs variantes) n'y figurent jamais.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pyarrow.parquet as pq

from autodebug.task_spec import agent_view, install_script  # noqa: F401  (agent_view ré-exporté)

ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "data" / "raw" / "nebius__SWE-rebench" / "data" / "filtered-00000-of-00001.parquet"

STATUTS = ("PASSED", "FAILED", "ERROR", "SKIPPED", "XFAIL", "XPASS")
PASSANTS = ("PASSED", "XFAIL")  # grading.test_passed (SWE-bench-fork)


LIVE_PARQUETS = sorted(
    (ROOT / "data" / "raw" / "SWE-bench-Live__SWE-bench-Live" / "data").glob("*.parquet")
)
LIVE_TIMEOUT_S = 3600  # suite complète (jusqu'à plusieurs milliers de tests)
# SWE-rebench-leaderboard : source de final.txt, ablation.txt et compare.txt (eval/inventory.py).
LEADERBOARD_PARQUETS = sorted(
    (ROOT / "data" / "raw" / "nebius__SWE-rebench-leaderboard" / "data").glob("*.parquet")
)

# Fichiers de test_patch qui ne sont pas passés à la commande de test (SWE-bench-fork,
# constants/__init__.py ; « csv » sans point comme dans l'original).
NON_TEST_EXTS = (
    ".json", ".png", "csv", ".txt", ".md", ".jpg", ".jpeg", ".pkl", ".yml", ".yaml", ".toml",
)  # fmt: skip
MARQUE_INSTALL = "[harnais] installation non bloquante"


def procedure_officielle(spec: dict) -> dict:
    """Spécification adaptée à une image préconstruite : seule ``install`` est rejouée.

    - dépendances (``packages``, ``pip_packages``) vidées : déjà dans l'image ; les rejouer
      échouait (chemins conda ``file://`` des ``requirements``, par exemple) ;
    - ``unset PIP_NO_BUILD_ISOLATION`` : ``autodebug.task_spec`` exporte la variable à 0, ce que
      pip lit comme « isolation de build désactivée » (backend flit_core introuvable) ;
    - échec non bloquant, signalé dans le journal par ``MARQUE_INSTALL``.

    La même spécification sert au harnais et aux conteneurs des agents (``load_task``).
    """
    install = str(spec.get("install") or "").strip()
    if install:
        install = f'unset PIP_NO_BUILD_ISOLATION; ( {install} ) || echo "{MARQUE_INSTALL} : rc=$?"'
    return {**spec, "packages": "", "pip_packages": [], "install": install}


def live_to_task(row: dict) -> dict:
    """Ligne SWE-bench-Live -> format commun du harnais.

    Image préinstallée (``rebuild_cmds`` vide pour les tâches de tuning) : aucune installation.
    Test : ``test_cmds[0]`` sur la suite complète, comme l'évaluation officielle ; les commandes
    suivantes servent de repli si la première ne produit aucun statut.
    """
    cmds = list(row.get("test_cmds") or [])
    row["install_config"] = {
        "install": " && ".join(row.get("rebuild_cmds") or []),
        "test_cmd": cmds[0] if cmds else "pytest -rA",
        "test_cmds": cmds,
        "suite_complete": True,
        "timeout_s": LIVE_TIMEOUT_S,
        "source": "SWE-bench-Live",
    }
    row["requirements"] = None
    return row


def rebench_to_task(row: dict) -> dict:
    """Ligne SWE-rebench (ou leaderboard) -> format commun, installation officielle.

    ``docker_image`` : sans étiquette (le leaderboard donne « …:latest », les autres jeux non ; le
    reste du code ajoute « :latest »).
    """
    ic = row["install_config"]
    row["install_config"] = procedure_officielle(ic if isinstance(ic, dict) else json.loads(ic))
    row["docker_image"] = str(row.get("docker_image") or "").removesuffix(":latest")
    row.setdefault("requirements", None)
    return row


def load_task(instance_id: str) -> dict:
    """Ligne complète de la tâche (SWE-rebench, leaderboard, sinon SWE-bench-Live)."""
    for row in pq.read_table(PARQUET).to_pylist():
        if row["instance_id"] == instance_id:
            return rebench_to_task(row)
    for path in LEADERBOARD_PARQUETS:
        for row in pq.read_table(path).to_pylist():
            if row["instance_id"] == instance_id:
                return rebench_to_task(row)
    for path in LIVE_PARQUETS:
        for row in pq.read_table(path).to_pylist():
            if row["instance_id"] == instance_id:
                return live_to_task(row)
    raise KeyError(f"tâche absente du jeu de données : {instance_id}")


def test_files(test_patch: str) -> list[str]:
    """Fichiers de test_patch passés à la commande de test, comme SWE-bench : ni les fichiers
    supprimés, ni les fichiers de données (``NON_TEST_EXTS``)."""
    out: list[str] = []
    for bloc in re.split(r"(?m)^(?=diff --git )", test_patch or ""):
        m = re.match(r"diff --git a/(\S+) b/", bloc)
        if not m or re.search(r"(?m)^deleted file mode ", bloc.split("\n@@", 1)[0]):
            continue
        if not m.group(1).endswith(NON_TEST_EXTS):
            out.append(m.group(1))
    return out


def parse_log_pytest(output: str) -> dict[str, str]:
    """Statut par identifiant, comme ``parse_log_pytest`` de SWE-bench-fork : ligne commençant
    par un statut, « - message » retiré des lignes FAILED, identifiant coupé au premier espace,
    la dernière ligne gagne (dans le résumé ``-rA``, les échecs suivent les réussites)."""
    status: dict[str, str] = {}
    for line in output.splitlines():
        if not line.startswith(STATUTS):
            continue
        if line.startswith("FAILED"):
            line = line.replace(" - ", " ")
        mots = line.split()
        if len(mots) > 1:
            status[mots[1]] = mots[0]
    return status


def status_of(status: dict[str, str], test_id: str) -> str | None:
    """Statut d'un identifiant du jeu : égalité EXACTE (None = absent = échec). Une recherche par
    préfixe faisait passer « test_x » en échec grâce à « test_x_autre » réussi."""
    return status.get(test_id)


def evaluate_outcome(status: dict[str, str], f2p: list[str], p2p: list[str]) -> dict:
    """Règle « résolu » : tous les FAIL_TO_PASS et tous les PASS_TO_PASS passent."""
    f2p_st = {t: status_of(status, t) for t in f2p}
    p2p_st = {t: status_of(status, t) for t in p2p}
    f2p_ok = all(s in PASSANTS for s in f2p_st.values())
    p2p_ok = all(s in PASSANTS for s in p2p_st.values())
    return {
        "resolu": bool(f2p) and f2p_ok and p2p_ok,
        "f2p_passent": sum(s in PASSANTS for s in f2p_st.values()),
        "f2p_total": len(f2p),
        "p2p_passent": sum(s in PASSANTS for s in p2p_st.values()),
        "p2p_total": len(p2p),
        "f2p_detail": f2p_st,
        "p2p_echecs": [t for t, s in p2p_st.items() if s not in PASSANTS][:20],
        "p2p_echecs_tous": [t for t, s in p2p_st.items() if s not in PASSANTS],
    }


def resolu_ajuste(outcome: dict, p2p_exclus: list[str]) -> bool:
    """Règle ajustée : tous les FAIL_TO_PASS, et les PASS_TO_PASS qui passent avec le patch de
    référence dans cet environnement (``p2p_exclus`` = P2P en échec avec la référence)."""
    if not outcome.get("f2p_total") or outcome.get("timed_out"):
        return False
    if outcome.get("f2p_passent") != outcome.get("f2p_total"):
        return False
    return set(outcome.get("p2p_echecs_tous") or []) <= set(p2p_exclus)


class SpecHarness:
    """Évalue des patchs dans un conteneur, selon la spécification de la tâche."""

    def __init__(self, sandbox, task: dict, *, timeout_s: float = 900.0) -> None:
        self.sb = sandbox
        self.task = task
        self.spec = task["install_config"]
        self.timeout_s = float(self.spec.get("timeout_s") or timeout_s)
        self.install_rc: int | None = None
        self.install_note: str = ""

    def setup(self) -> int:
        """Installation selon la spécification (une fois), puis coupure du réseau.

        Renvoie 0 si l'installation réussit ; ``self.network_cut`` dit si le réseau est coupé.
        """
        res = self.sb.run_script(
            install_script(self.spec, self.task.get("requirements")), timeout_s=1800
        )
        self.install_rc = res.returncode
        if (
            self.install_rc != 0
        ):  # diagnostic : fin du journal d'installation, conservé dans le résultat
            self.install_tail = self.sb.shell("tail -n 30 /tmp/install.log", timeout_s=60).stdout[
                -1500:
            ]
            self.install_tail += f"\n[stdout script] {res.stdout[-300:]}"
        else:  # échec non bloquant de ``install`` : gardé comme diagnostic
            note = self.sb.shell(
                f"grep -qF '{MARQUE_INSTALL}' /tmp/install.log 2>/dev/null "
                "&& tail -n 15 /tmp/install.log",
                timeout_s=60,
            )
            self.install_note = (note.stdout or "")[-1500:] if note.returncode == 0 else ""
        if self.spec.get("suite_complete"):
            # SWE-bench-Live : l'évaluation officielle tourne avec le réseau (des tests lisent des
            # URL). Conteneur du harnais seulement ; ceux des agents restent coupés.
            self.network_cut = False
        else:
            self.network_cut = self.sb.cut_network() if hasattr(self.sb, "cut_network") else True
        return self.install_rc

    def evaluate(self, agent_diff: str | None = None, agent_edits: list | None = None) -> dict:
        """Résultat pour un patch de l'agent : diff (A0) ou édits SEARCH/REPLACE (A1).

        Chaîne vide / None partout = pas de patch (référence de la règle « 0/3 »).
        """
        sb, task = self.sb, self.task
        out: dict = {"instance_id": task["instance_id"], "patch_agent_rc": None}
        if self.install_rc != 0:
            # Environnement non installé : aucun verdict (ne pas compter un échec d'environnement).
            out.update(resolu=False, raison=f"installation échouée (rc {self.install_rc})")
            return out
        sb.reset(keep=[])
        if agent_edits:
            try:
                sb.apply(agent_edits)
                out["patch_agent_rc"] = 0
            except Exception as exc:  # EditError : édit non applicable
                out["patch_agent_rc"] = 1
                out.update(resolu=False, raison=f"édits non applicables : {str(exc)[:160]}")
                return out
        elif agent_diff and agent_diff.strip():
            r = sb.apply_patch(agent_diff)
            out["patch_agent_rc"] = r.returncode
            if r.returncode != 0:
                out.update(resolu=False, raison="patch de l'agent non applicable")
                return out
        r = sb.apply_patch(task["test_patch"])
        out["test_patch_rc"] = r.returncode
        if r.returncode != 0:
            out.update(resolu=False, raison="test_patch non applicable")
            return out
        if self.spec.get("suite_complete"):
            cmds = list(self.spec.get("test_cmds") or [self.spec["test_cmd"]])
        else:
            files = test_files(task["test_patch"])
            cmds = [f"{self.spec['test_cmd']} {' '.join(files)}"]
        status: dict[str, str] = {}
        # Repli : commande suivante tant qu'aucun test ne passe (collecte cassée, ex. un fichier
        # que la commande suivante ignore) ; on garde la commande qui fait passer le plus de tests.
        best = None
        for cmd in cmds:
            r = sb.shell(cmd, timeout_s=self.timeout_s)
            st = parse_log_pytest(r.stdout)
            n_ok = sum(v == "PASSED" for v in st.values())
            if best is None or n_ok > best[2]:
                best = (r, st, n_ok, cmd)
            if n_ok:
                break
        res, status, _, out["commande_test"] = best
        out["test_rc"] = res.returncode
        out["timed_out"] = res.timed_out
        if not status:
            # Aucun statut lu : la suite n'a pas tourné (collecte ou import cassés par
            # l'environnement).
            # Ce n'est ni un succès ni un échec du patch : environnement invalide, à traiter à part.
            out.update(
                resolu=False,
                environnement_invalide=True,
                raison="aucun statut de test lu (suite non exécutée)",
                sortie_fin=(res.stdout or "")[-1500:],  # diagnostic du harnais seulement
            )
            return out
        out.update(evaluate_outcome(status, list(task["FAIL_TO_PASS"]), list(task["PASS_TO_PASS"])))
        if res.timed_out:
            out.update(resolu=False, raison="délai dépassé")
        elif "resolu" not in out:
            out.update(resolu=False)
        return out
