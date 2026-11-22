"""E4 : réévaluation des diffs d'A0 déjà produits (sans relancer l'agent ni le LLM).

Pendant la nuit du 22/11/2026, E4 passait le diff d'A0 par ``strip()`` avant ``git apply`` :
le saut de ligne final disparaissait et git refusait le patch (« corrupt patch », rc 128). Toutes
les évaluations d'A0 de ces checkpoints sont donc fausses. Les diffs, eux, sont intacts dans
chaque checkpoint (champ ``a0.diff``).

Pour chaque checkpoint de eval/results/tuning_a0_a1/ dont ``eval_a0`` n'est pas réévalué :
pull de l'image, conteneur du harnais, installation, évaluation du diff tel quel, règle stricte
et règle ajustée (P2P exclus = ceux en échec avec la référence, dans ``controle``), écriture dans
le checkpoint (``eval_a0``, ``eval_a0_reevalue`` = true), suppression de l'image.
Une tâche par conteneur, pas de LLM : environ 5 à 15 min par tâche (pull compris).

Usage : python -m uv run python -m eval.e4_reeval_a0 [ID ...]
"""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CK = ROOT / "eval" / "results" / "tuning_a0_a1"


def main() -> int:
    import docker
    from eval.e4_night import first_cause_a1, log, slug
    from eval.swe_harness import SpecHarness, load_task, resolu_ajuste

    from autodebug.sandbox_podman import PIPE, PodmanSandbox, pull_image

    only = set(sys.argv[1:])
    cl = docker.DockerClient(base_url=PIPE, timeout=3600)
    files = sorted(CK.glob("*.json"))
    todo = []
    for f in files:
        rec = json.loads(f.read_text(encoding="utf-8"))
        if only and rec["instance_id"] not in only:
            continue
        diff = (rec.get("a0") or {}).get("diff") or ""
        if rec.get("env_invalide") or rec.get("eval_a0_reevalue") or not diff.strip():
            continue
        todo.append((f, rec, diff))
    log(f"réévaluation A0 : {len(todo)} tâches")
    for n, (f, rec, diff) in enumerate(todo, start=1):
        iid = rec["instance_id"]
        task = load_task(iid)
        image = f"{task['docker_image']}:latest"
        try:
            cl.images.get(image)
        except docker.errors.ImageNotFound:
            pull_image(task["docker_image"])
        name = f"e4-r-{slug(iid)}"
        with contextlib.suppress(Exception):
            cl.containers.get(name).remove(force=True)
        sb = PodmanSandbox(image, client=cl, name=name, network="bridge", mem_limit="3g")
        try:
            h = SpecHarness(sb, task)
            if h.setup() != 0:
                log(f"[{n}/{len(todo)}] {iid} : installation échouée, non réévaluée")
                continue
            ev = h.evaluate(diff)
            exclus = (rec.get("controle") or {}).get("p2p_exclus") or []
            ev["resolu_ajuste"] = resolu_ajuste(ev, exclus)
            ev.pop("f2p_detail", None)
            ev.pop("p2p_echecs_tous", None)
            rec["eval_a0"] = ev
            rec["eval_a0_reevalue"] = True
            rec["cause_a1"] = first_cause_a1(rec)
            f.write_text(
                json.dumps(rec, ensure_ascii=False, indent=1, default=str),
                encoding="utf-8",
                newline="\n",
            )
            log(
                f"[{n}/{len(todo)}] {iid} : A0 réévalué, résolu {ev.get('resolu')} "
                f"(ajusté {ev['resolu_ajuste']}), patch rc {ev.get('patch_agent_rc')}"
            )
        finally:
            sb.close()
            with contextlib.suppress(Exception):
                cl.images.remove(image, force=True)
    from eval.e4_report import main as report

    report()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
