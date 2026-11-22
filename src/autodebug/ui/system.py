"""Sondes de l'écran Système : llama-server, GPU, Podman, disque.

Chaque sonde a un délai court et ne lève jamais : en cas d'échec, elle renvoie ``ok=False`` et un
message. Aucune valeur n'est inventée : une mesure absente vaut ``None`` (affichée « non mesuré »).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from autodebug.config import DATA_DIR, REPO_ROOT

LLAMA_URL = "http://127.0.0.1:8080"
LLM_LOG_DIR = DATA_DIR / "logs"
LLAMA_UI_LOG = LLM_LOG_DIR / "llama-ui.log"
LLAMA_MODELS = ("2b", "9b")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class Probe:
    ok: bool
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


def _run(cmd: list[str], timeout: float = 6.0) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _get_json(url: str, timeout: float = 2.0) -> Any | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def last_llm_speed(log_dir: Path = LLM_LOG_DIR) -> dict[str, Any] | None:
    """Vitesse de génération du dernier appel journalisé (champ ``timings`` de llama-server)."""
    if not log_dir.is_dir():
        return None
    logs = sorted(log_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in logs[:5]:
        try:
            with path.open("rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                fh.seek(max(0, size - 400_000))
                tail = fh.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in reversed(tail):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            timings = rec.get("timings") or {}
            tg = timings.get("predicted_per_second")
            if tg:
                return {
                    "tg": round(float(tg), 1),
                    "pp": round(float(timings.get("prompt_per_second") or 0), 1) or None,
                    "ts": rec.get("ts"),
                    "source": path.name,
                }
    return None


def probe_llama(base_url: str = LLAMA_URL) -> Probe:
    health = _get_json(f"{base_url}/health")
    if not health or health.get("status") != "ok":
        state = "hors ligne" if health is None else f"état « {health.get('status')} »"
        return Probe(False, f"llama-server {state} ({base_url})", {"speed": last_llm_speed()})
    props = _get_json(f"{base_url}/props") or {}
    model_path = props.get("model_path") or ""
    n_ctx = (props.get("default_generation_settings") or {}).get("n_ctx") or props.get("n_ctx")
    return Probe(
        True,
        "en ligne",
        {
            "url": base_url,
            "model": Path(model_path).name if model_path else None,
            "n_ctx": n_ctx,
            "speed": last_llm_speed(),
        },
    )


def probe_gpu() -> Probe:
    query = "name,memory.used,memory.total,utilization.gpu,temperature.gpu,driver_version"
    res = _run(["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"])
    if res is None or res.returncode != 0 or not res.stdout.strip():
        return Probe(False, "nvidia-smi indisponible")
    parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
    if len(parts) < 6:
        return Probe(False, f"sortie inattendue de nvidia-smi : {res.stdout.strip()[:120]}")

    def num(x: str) -> float | None:
        try:
            return float(x)
        except ValueError:
            return None

    used, total = num(parts[1]), num(parts[2])
    return Probe(
        True,
        parts[0],
        {
            "name": parts[0],
            "vram_used": used,
            "vram_total": total,
            "vram_pct": round(100 * used / total) if used is not None and total else None,
            "util": num(parts[3]),
            "temp": num(parts[4]),
            "driver": parts[5],
        },
    )


def probe_podman() -> Probe:
    res = _run(["podman", "machine", "list", "--format", "json"])
    if res is None:
        return Probe(False, "podman introuvable")
    if res.returncode != 0:
        return Probe(False, (res.stderr or res.stdout).strip()[:200] or "erreur podman")
    try:
        machines = json.loads(res.stdout or "[]")
    except ValueError:
        return Probe(False, "sortie inattendue de podman")
    if not machines:
        return Probe(False, "aucune machine Podman")
    m = next((x for x in machines if x.get("Running")), machines[0])
    running = bool(m.get("Running"))

    def gib(v: Any) -> float | None:
        try:
            return round(int(v) / 2**30, 1)
        except (TypeError, ValueError):
            return None

    return Probe(
        running,
        "machine démarrée" if running else "machine arrêtée",
        {
            "name": m.get("Name"),
            "cpus": m.get("CPUs"),
            "memory_gib": gib(m.get("Memory")),
            "disk_gib": gib(m.get("DiskSize")),
            "vmtype": m.get("VMType"),
            "last_up": (m.get("LastUp") or "")[:16].replace("T", " ") or None,
        },
    )


def probe_disk(path: Path = DATA_DIR) -> Probe:
    target = path if path.exists() else REPO_ROOT
    try:
        usage = shutil.disk_usage(target)
    except OSError as exc:
        return Probe(False, f"disque illisible : {exc}")
    free_gb = usage.free / 1e9
    return Probe(
        free_gb >= 20,
        "espace suffisant" if free_gb >= 20 else "moins de 20 Go libres",
        {
            "path": str(target),
            "drive": Path(target).anchor or str(target),
            "free_gb": round(free_gb, 1),
            "total_gb": round(usage.total / 1e9, 1),
            "used_pct": round(100 * usage.used / usage.total) if usage.total else None,
        },
    )


def collect() -> dict[str, Probe]:
    """Lance les quatre sondes en parallèle (la page reste rapide même si l'une traîne)."""
    probes = {"llm": probe_llama, "gpu": probe_gpu, "podman": probe_podman, "disk": probe_disk}
    with ThreadPoolExecutor(max_workers=len(probes)) as pool:
        futures = {k: pool.submit(fn) for k, fn in probes.items()}
        return {k: f.result() for k, f in futures.items()}


def collected_at() -> str:
    return datetime.now().strftime("%H:%M:%S")


# ---------- démarrer / arrêter llama-server ----------


def start_llama(model: str) -> Probe:
    """Lance ``scripts/llama-server.ps1 -Model <model>`` dans un processus détaché (127.0.0.1)."""
    if model not in LLAMA_MODELS:
        return Probe(False, f"modèle inconnu : {model}")
    if probe_llama().ok:
        return Probe(False, "llama-server répond déjà sur 127.0.0.1:8080")
    if sys.platform != "win32":
        return Probe(False, "démarrage pris en charge sous Windows uniquement")
    script = REPO_ROOT / "scripts" / "llama-server.ps1"
    LLAMA_UI_LOG.parent.mkdir(parents=True, exist_ok=True)
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | _NO_WINDOW
    with LLAMA_UI_LOG.open("ab") as log:
        subprocess.Popen(
            ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Model", model],
            cwd=REPO_ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
        )
    return Probe(
        True,
        f"Démarrage du modèle {model} demandé. Le chargement prend environ une minute ; "
        f"journal : {LLAMA_UI_LOG}",
    )


def stop_llama() -> Probe:
    """Arrête tous les processus llama-server.exe de la machine."""
    if sys.platform != "win32":
        return Probe(False, "arrêt pris en charge sous Windows uniquement")
    res = _run(["taskkill", "/IM", "llama-server.exe", "/F"], timeout=15)
    if res is None:
        return Probe(False, "taskkill indisponible")
    if res.returncode != 0:
        return Probe(False, "aucun processus llama-server en cours")
    return Probe(True, "llama-server arrêté")
