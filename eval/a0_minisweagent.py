"""E3 : baseline A0 = mini-swe-agent (MIT) avec le 9B local, dans le conteneur de la tâche.

- Modèle : LitellmTextbasedModel (format à blocs de code, sans appels d'outils), vers llama-server
  (API compatible OpenAI, http://127.0.0.1:8080/v1).
- Environnement : PodmanEnvironment, qui exécute chaque commande dans le conteneur de la tâche
  (environnement testbed, réseau coupé). Fin : ``COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT``.
- Anti-fuite : l'agent ne reçoit que ``problem_statement`` (vue autorisée, task_spec.py).
- Budget : limite de temps murale par tâche (défaut 20 min), pas de limite de pas ni de coût.
- Sortie : le diff des modifications de l'agent (``git add -A && git diff --cached``),
  par le harnais (eval/swe_harness.py).

Usage (module) : uv run python -m eval.a0_minisweagent  (smoke test sur une tâche)
"""

from __future__ import annotations

import platform
import shlex
from importlib.resources import files
from typing import Any

import yaml

from autodebug.sandbox_podman import PodmanSandbox
from autodebug.task_spec import agent_view

MODEL_NAME = "openai/qwen3.5-9b"
API_BASE = "http://127.0.0.1:8080/v1"
WORKDIR = "/testbed"
COMMAND_TIMEOUT_S = 120


def load_textbased_config() -> dict[str, Any]:
    """Configuration texte par défaut de mini-swe-agent, telle que livrée avec le paquet."""
    text = files("minisweagent.config").joinpath("mini_textbased.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


class PodmanEnvironment:
    """Environnement mini-swe-agent : chaque commande s'exécute dans le conteneur de la tâche."""

    def __init__(self, sb: PodmanSandbox, *, cwd: str = WORKDIR) -> None:
        self.sb = sb
        self.cwd = cwd
        self.config = type("Cfg", (), {"cwd": cwd, "timeout": COMMAND_TIMEOUT_S})()

    def execute(self, action: dict, cwd: str = "", *, timeout: int | None = None) -> dict[str, Any]:
        from minisweagent.exceptions import Submitted

        command = action.get("command", "")
        limit = int(timeout or COMMAND_TIMEOUT_S)
        script = (
            f"cd {shlex.quote(cwd or self.cwd)} && timeout {limit} bash -c {shlex.quote(command)}"
        )
        res = self.sb._sh(script)
        output = {
            "output": (res.stdout or "") + (res.stderr or ""),
            "returncode": res.returncode,
            "exception_info": "",
        }
        lines = output["output"].lstrip().splitlines(keepends=True)
        if (
            lines
            and lines[0].strip() == "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
            and res.returncode == 0
        ):
            submission = "".join(lines[1:])
            raise Submitted(
                {
                    "role": "exit",
                    "content": submission,
                    "extra": {"exit_status": "Submitted", "submission": submission},
                }
            )
        return output

    def get_template_vars(self, **kwargs) -> dict[str, Any]:
        return {"cwd": self.cwd, **platform.uname()._asdict(), **kwargs}

    def serialize(self) -> dict:
        return {"info": {"config": {"environment": {"cwd": self.cwd}}}}


def agent_diff(sb: PodmanSandbox) -> str:
    """Diff des modifications de l'agent (fichiers suivis et nouveaux, hors installation)."""
    res = sb._sh(
        "git add -A && git -c core.autocrlf=false diff --cached -- . ':(exclude)*.egg-info'"
    )
    return res.stdout


def run_a0(sb: PodmanSandbox, task: dict, *, wall_time_s: int = 1200, step_limit: int = 0) -> dict:
    """Lance mini-swe-agent sur la tâche (vue autorisée) ; renvoie le diff et les compteurs."""
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.models.litellm_textbased_model import LitellmTextbasedModel

    view = agent_view(task)  # garde-fou : jamais de patch ni de tests
    cfg = load_textbased_config()
    mcfg = dict(cfg["model"])
    mcfg["model_name"] = MODEL_NAME
    mcfg["model_kwargs"] = {
        **mcfg.get("model_kwargs", {}),
        "api_base": API_BASE,
        "api_key": "local",
        "temperature": 0.0,
        "max_tokens": 1024,
    }
    mcfg["cost_tracking"] = "ignore_errors"  # modèle local : pas de tarif connu
    model = LitellmTextbasedModel(**mcfg)
    env = PodmanEnvironment(sb)
    acfg = dict(cfg["agent"])
    acfg.update(step_limit=step_limit, cost_limit=0.0, wall_time_limit_seconds=wall_time_s)
    agent = DefaultAgent(model, env, **acfg)
    result = agent.run(task=view["problem_statement"])
    return {
        "exit_status": result.get("exit_status"),
        "n_appels_modele": agent.n_calls,
        "diff": agent_diff(sb),
    }
