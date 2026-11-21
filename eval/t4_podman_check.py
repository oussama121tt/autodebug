"""T4 : vérifie le bac à sable Podman sur deux tâches de tuning.txt (SWE-rebench).

Pour chaque tâche :
  1. conteneur (réseau coupé, mem_limit 4 Go) depuis l'image pullée ; HEAD = base_commit ;
  2. patch de tests appliqué (git apply) ;
  3. FAIL_TO_PASS : doit ÉCHOUER avant le patch de référence ;
  4. patch de référence appliqué ; FAIL_TO_PASS doit PASSER ;
  5. reset() puis FAIL_TO_PASS : doit à nouveau ÉCHOUER (le reset restaure le dépôt) ;
  6. conteneur supprimé. Les images sont supprimées à la fin du script.
Mesures : pull, création, démarrage, exécution des tests, mémoire du conteneur, RAM hôte.

Usage : uv run python -m eval.t4_podman_check
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import docker
import pyarrow.parquet as pq

from autodebug.sandbox_podman import PIPE, PodmanSandbox

ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "data" / "raw" / "nebius__SWE-rebench" / "data" / "filtered-00000-of-00001.parquet"
OUT = ROOT / "data" / "t4" / "result.json"
TASKS = ["construct__construct-1040", "scottwernervt__favicon-17"]
PULL = ROOT / "data" / "t4" / "pull.json"
PYTEST = ["-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider"]


def load_tasks() -> dict[str, dict]:
    want = set(TASKS)
    found = {}
    for row in pq.read_table(PARQUET).to_pylist():
        if row["instance_id"] in want:
            found[row["instance_id"]] = row
    missing = want - found.keys()
    if missing:
        raise SystemExit(f"tâches absentes du parquet : {sorted(missing)}")
    return found


def host_ram_mb() -> float:
    import subprocess

    out = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    return round(int(out) / 1024, 0) if out.isdigit() else float("nan")


def summarize(res) -> dict:
    # Le résumé pytest est dans stdout ; stderr ne contient que des avertissements.
    m = re.findall(r"(\d+) (passed|failed|errors?)\b", res.stdout)
    return {
        "rc": res.returncode,
        "timed_out": res.timed_out,
        "compte": dict((k.rstrip("s"), int(v)) for v, k in m),
        "fin": (res.stdout + res.stderr)[-240:],
    }


def main() -> int:
    tasks = load_tasks()
    pulls = json.loads(PULL.read_text(encoding="utf-8")) if PULL.exists() else {}
    client = docker.DockerClient(base_url=PIPE, timeout=600)
    results: dict = {}
    for iid in TASKS:
        row = tasks[iid]
        image = f"{row['docker_image']}:latest"
        f2p = list(row["FAIL_TO_PASS"])
        entry: dict = {
            "image": image,
            "base_commit": row["base_commit"],
            "pull": pulls.get(image.rsplit(":", 1)[0]),
            "fail_to_pass": f2p,
            "ram_hote_debut_mo": host_ram_mb(),
        }
        sb = PodmanSandbox(image, client=client, name=f"t4-{iid}".replace("__", "-")[:60])
        entry["creation_s"] = round(sb.timings.create_s, 2)
        entry["demarrage_s"] = round(sb.timings.start_s, 2)
        try:
            head_out = sb._sh("git rev-parse HEAD").stdout.strip()
            entry["head_egal_base"] = head_out == row["base_commit"]
            entry["reseau"] = sb._sh(
                "getent hosts pypi.org >/dev/null 2>&1; echo $?"
            ).stdout.strip()
            t = sb.apply_patch(row["test_patch"])
            entry["patch_tests_rc"] = t.returncode
            r1 = sb.run(PYTEST + f2p)
            entry["avant_patch"] = summarize(r1)
            entry["avant_patch"]["exec_s"] = round(sb.timings.exec_s[-1], 2)
            g = sb.apply_patch(row["patch"])
            entry["patch_reference_rc"] = g.returncode
            r2 = sb.run(PYTEST + f2p)
            entry["apres_patch"] = summarize(r2)
            entry["apres_patch"]["exec_s"] = round(sb.timings.exec_s[-1], 2)
            sb.reset(keep=[])
            entry["git_status_apres_reset"] = sb._sh(
                "git status --porcelain | wc -l"
            ).stdout.strip()
            r3 = sb.run(PYTEST + f2p)
            entry["apres_reset"] = summarize(r3)
            stats = sb.container.stats(stream=False)
            entry["memoire_conteneur_mo"] = round(
                stats["memory_stats"].get("usage", 0) / 1024**2, 0
            )
            entry["ram_hote_fin_mo"] = host_ram_mb()
            # Après reset, le patch de tests est retiré : le test n'existe plus (rc 4).
            # et le dépôt doit être propre. Un test encore présent après reset = reset défaillant.
            propre = entry["git_status_apres_reset"] == "0"
            entry["verdict"] = (
                "OK"
                if (
                    r1.returncode == 1
                    and r2.returncode == 0
                    and r3.returncode == 4
                    and t.returncode == 0
                    and g.returncode == 0
                    and propre
                )
                else "NON CONFORME"
            )
        finally:
            sb.close()
        results[iid] = entry
        print(
            iid,
            entry["verdict"],
            "avant rc",
            entry["avant_patch"]["rc"],
            "apres rc",
            entry["apres_patch"]["rc"],
            flush=True,
        )
    for image in {e["image"] for e in results.values()}:
        try:
            client.images.remove(image, force=True)
            print("image supprimee :", image, flush=True)
        except docker.errors.DockerException as exc:
            print("suppression echouee :", image, exc, flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(results, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8",
        newline="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
