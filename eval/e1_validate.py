"""E1 : validation du harnais sur 3 tâches de tuning.txt.

Critère : patch de référence -> 3/3 résolus ; patch vide -> 0/3.
Usage : uv run python -m eval.e1_validate
"""

from __future__ import annotations

import contextlib
import json
import sys
import time
from pathlib import Path

import docker
import requests
from eval.swe_harness import SpecHarness, agent_view, load_task

from autodebug.sandbox_podman import PIPE, PodmanSandbox, pull_image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "results" / "e1_harness.json"
# Exclues (environnement invalide, constat dans docs/e1_harnais.md) :
# - favicon-17 : son spec (pytest==7.0.1 épinglé) casse pytest-asyncio de l'image ;
# - lstmcpipe-399 : un PASS_TO_PASS télécharge depuis cccta-dataserver.in2p3.fr, nom qui ne se
#   résout plus (échec même réseau ouvert).
TASKS = [
    "construct__construct-1040",
    "datalad__datalad-next-134",
    "reata__sqllineage-550",
]


def pull_with_retry(client, repo: str, attempts: int = 3) -> float:
    """Pull chronométré ; réessaie si le flux est coupé (incident transitoire de l'API)."""
    for n in range(1, attempts + 1):
        t0 = time.perf_counter()
        try:
            client.images.pull(repo, tag="latest")
            return round(time.perf_counter() - t0, 1)
        except (requests.exceptions.ConnectionError, docker.errors.APIError) as exc:
            print(f"pull {repo} essai {n}/{attempts} échoué : {str(exc)[:160]}", flush=True)
            time.sleep(10)
    raise RuntimeError(f"pull impossible après {attempts} essais : {repo}")


def main() -> int:
    client = docker.DockerClient(base_url=PIPE, timeout=3600)
    tasks = [a for a in sys.argv[1:] if not a.startswith("--")] or TASKS
    out_path = OUT
    for a in sys.argv[1:]:
        if a.startswith("--sortie="):
            out_path = ROOT / a.split("=", 1)[1]
    results = {}
    # Fusion : les tâches déjà validées sont gardées, celles relancées remplacées.
    if out_path == OUT and OUT.exists():
        results = {
            k: v
            for k, v in json.loads(OUT.read_text(encoding="utf-8"))["taches"].items()
            if k in TASKS
        }
    for iid in tasks:
        task = load_task(iid)
        image = f"{task['docker_image']}:latest"
        pull_s = None
        try:
            client.images.get(image)
        except docker.errors.NotFound:
            pull_s = pull_image(task["docker_image"])
        entry: dict = {"image": image, "pull_s": pull_s, "vue_agent": sorted(agent_view(task))}
        # Réseau ouvert seulement pendant l'installation de la spécification (setup coupe ensuite).
        sb = PodmanSandbox(
            image,
            client=client,
            name=f"e1-{iid}".replace("__", "-")[:60],
            network="bridge",
        )
        try:
            h = SpecHarness(sb, task)
            t0 = time.perf_counter()
            entry["install_rc"] = h.setup()
            entry["install_tail"] = getattr(h, "install_tail", "")
            entry["install_s"] = round(time.perf_counter() - t0, 1)
            t1 = time.perf_counter()
            entry["reference"] = h.evaluate(task["patch"])
            entry["reference_s"] = round(time.perf_counter() - t1, 1)
            entry["vide"] = h.evaluate("")
        finally:
            sb.close()
        results[iid] = entry
        print(
            iid,
            "install",
            entry["install_rc"],
            "| reference resolu",
            entry["reference"]["resolu"],
            "| vide resolu",
            entry["vide"]["resolu"],
            flush=True,
        )
    n_ref = sum(e["reference"]["resolu"] for e in results.values())
    n_vide = sum(e["vide"]["resolu"] for e in results.values())
    summary = {
        "reference_resolus": f"{n_ref}/{len(results)}",
        "vide_resolus": f"{n_vide}/{len(results)}",
    }
    print(summary, flush=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(
            {"resume": summary, "taches": results}, ensure_ascii=False, indent=1, default=str
        ),
        encoding="utf-8",
        newline="\n",
    )
    if "--supprimer-images" in sys.argv:  # par défaut, gardées pour E4 (qui les supprime)
        for e in results.values():
            with contextlib.suppress(docker.errors.DockerException):
                client.images.remove(e["image"], force=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
