"""Garde-fou anti-fuite : ce que l'agent a le droit de voir d'une tâche.

L'agent ne reçoit JAMAIS le patch de référence, le patch de tests, ni les listes FAIL_TO_PASS /
PASS_TO_PASS (ni leurs variantes). Seuls les champs ci-dessous sont transmis. Le harnais
(eval/swe_harness.py) utilise ces mêmes champs interdits, et seul le harnais les lit.
"""

from __future__ import annotations

from typing import Any

AGENT_FIELDS = ("instance_id", "repo", "base_commit", "problem_statement", "docker_image")
FORBIDDEN_FOR_AGENT = (
    "patch",
    "test_patch",
    "FAIL_TO_PASS",
    "PASS_TO_PASS",
    "FAIL_TO_FAIL",
    "PASS_TO_FAIL",
)


def install_commands(spec: dict[str, Any]) -> list[str]:
    """Commandes d'installation de la spécification (install_config), dans l'ordre de SWE-bench.

    1. dépendances : ``packages`` (fichier requirements, ou liste de paquets) ;
    2. ``pip_packages`` ;
    3. ``install`` (ex. ``pip install -e .[dev]``).
    Les étapes ``pre_install`` (apt) ne sont pas exécutées (dépôts à extensions compilées),
    compilées ; elles sont signalées dans la documentation de T4/E1.
    """
    import shlex

    cmds: list[str] = []
    packages = (spec.get("packages") or "").strip()
    if packages.endswith((".yml", ".yaml")):
        # Environnement conda (environment.yml) : déjà construit dans l'image SWE-rebench.
        packages = ""
    if packages.endswith(".txt"):
        reqs = (spec.get("reqs_path") or [packages])[0]
        cmds.append(f"python -m pip install -r {shlex.quote(reqs)}")
    elif packages:
        cmds.append("python -m pip install " + " ".join(shlex.quote(p) for p in packages.split()))
    # Une entrée peut grouper plusieurs paquets (« pytest pytest-xdist ») : découpe sur les espaces.
    pip_packages = [p for entry in (spec.get("pip_packages") or []) for p in str(entry).split()]
    if pip_packages:
        cmds.append("python -m pip install " + " ".join(shlex.quote(p) for p in pip_packages))
    if spec.get("install"):
        cmds.append(str(spec["install"]).strip())
    return cmds


def install_script(
    spec: dict[str, Any], requirements: str | None = None, log: str = "/tmp/install.log"
) -> str:
    """Script shell unique : commandes journalisées, code de sortie = premier échec (0 sinon).

    ``requirements`` : contenu de la colonne ``requirements`` du jeu. Comme SWE-bench, le
    fichier ``reqs_path`` (ex. requirements.txt) est écrit à partir de ce contenu, puis installé.
    """
    import re
    import shlex

    parts = ["export PIP_NO_BUILD_ISOLATION=0"]
    packages = (spec.get("packages") or "").strip()
    # reqs_path absent : le fichier porte le nom donné par ``packages`` (ex. requirements.txt).
    reqs_path = (spec.get("reqs_path") or [packages if packages.endswith(".txt") else ""])[0]
    if requirements and packages.endswith(".txt") and reqs_path:
        # Retire la référence au dépôt (« -e git+… ») : l'étape ``install`` s'en charge.
        kept = [line for line in requirements.splitlines() if not re.match(r"^\s*-e\s+git\+", line)]
        # Le dossier peut ne pas exister (ex. reqs_path = requirements/base.txt).
        parts.append(f'mkdir -p "$(dirname {shlex.quote(reqs_path)})"')
        parts.append(
            f"cat > {shlex.quote(reqs_path)} <<'__AD_REQS__'\n" + "\n".join(kept) + "\n__AD_REQS__"
        )
        # packaging < 22 épinglé : le setuptools récent de l'image appelle une option absente.
        # un argument absent de cette version (strip_trailing_zero). On épingle setuptools (<68).
        m = re.search(r"^\s*packaging==(\d+)\.", "\n".join(kept), re.M)
        if m and int(m.group(1)) < 22:
            parts.append(f"(python -m pip install 'setuptools<68' >> {log} 2>&1 || exit 1)")
    parts += [f"({cmd}) >> {log} 2>&1 || exit 1" for cmd in install_commands(spec)]
    return "\n".join([*parts, "exit 0"]) if parts else "exit 0"


# Installation du dépôt : une fois par conteneur. Le réseau n'est ouvert que pendant cette phase
# (dépendances PyPI de la spécification) ; il est coupé ensuite, avant les tests et l'agent.
INSTALL_CMD = "pip install --no-deps --no-build-isolation -e ."


class LeakError(RuntimeError):
    """Tentative de transmettre à l'agent un champ interdit."""


def agent_view(task: dict[str, Any]) -> dict[str, Any]:
    """Vue de la tâche transmise à l'agent : champs autorisés uniquement."""
    view = {k: task[k] for k in AGENT_FIELDS if k in task}
    leaked = set(view) & set(FORBIDDEN_FOR_AGENT)
    if leaked:  # ne peut pas arriver avec AGENT_FIELDS ; filet de sécurité
        raise LeakError(f"fuite interdite vers l'agent : {sorted(leaked)}")
    return view
