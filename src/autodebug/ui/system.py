"""Sondes de l'écran Système : llama-server, GPU, Podman, disque.

Chaque sonde a un délai court et ne lève jamais : en cas d'échec, elle renvoie ``ok=False`` et un
message. Aucune valeur n'est inventée : une mesure absente vaut ``None`` (affichée « non mesuré »).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from autodebug.config import DATA_DIR, REPO_ROOT

LLAMA_PORT = 8080
LLAMA_URL = f"http://127.0.0.1:{LLAMA_PORT}"
LLAMA_IMAGE = "llama-server.exe"
LLM_LOG_DIR = DATA_DIR / "logs"
LLAMA_UI_LOG = LLM_LOG_DIR / "llama-ui.log"
LLAMA_UI_STATE = LLM_LOG_DIR / "llama-ui.json"  # PID du lanceur démarré par l'interface
_START_LOCK = threading.Lock()  # deux clics rapprochés ne doivent lancer qu'un serveur
LAUNCHER_IMAGES = frozenset({"powershell.exe", "pwsh.exe"})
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


def parse_metrics(text: str) -> dict[str, float]:
    """Texte Prometheus de llama-server : ``llamacpp:<nom> <valeur>``, commentaires ignorés."""
    out: dict[str, float] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, raw = line.rpartition(" ")
        name = name.split("{", 1)[0].strip()
        if name.startswith("llamacpp:"):
            try:
                out[name.removeprefix("llamacpp:")] = float(raw)
            except ValueError:
                continue
    return out


def _rate(tokens: float, seconds: float) -> float | None:
    return round(tokens / seconds, 1) if tokens > 0 and seconds > 0 else None


def speed_from_metrics(m: dict[str, float]) -> dict[str, Any] | None:
    """Débits moyens depuis le démarrage, calculés sur les compteurs cumulés de llama-server.

    Les jauges ``predicted_tokens_seconds`` / ``prompt_tokens_seconds`` ne servent pas :
    llama-server les remet à zéro à chaque lecture de /metrics (elles dépendraient de qui a lu
    avant).
    """
    if "tokens_predicted_total" not in m:
        return None
    predicted = int(m["tokens_predicted_total"])
    prompt = int(m.get("prompt_tokens_total", 0))
    return {
        "tg": _rate(predicted, m.get("tokens_predicted_seconds_total", 0)),
        "pp": _rate(prompt, m.get("prompt_seconds_total", 0)),
        "tokens_predicted": predicted,
        "tokens_prompt": prompt,
        "requests_processing": int(m.get("requests_processing", 0)),
    }


def live_metrics(base_url: str = LLAMA_URL) -> dict[str, Any] | None:
    """Vitesse réelle depuis ``/metrics`` (llama-server lancé avec ``--metrics``), sinon None."""
    try:
        with urllib.request.urlopen(f"{base_url}/metrics", timeout=2.0) as resp:
            m = parse_metrics(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    return speed_from_metrics(m)


def probe_llama(base_url: str = LLAMA_URL) -> Probe:
    health = _get_json(f"{base_url}/health")
    if not health or health.get("status") != "ok":
        state = "hors ligne" if health is None else f"état « {health.get('status')} »"
        # Un processus peut écouter sans répondre encore (chargement du modèle) : les boutons
        # Démarrer / Arrêter en dépendent.
        listening = sys.platform == "win32" and bool(listener_pids(LLAMA_PORT))
        # llama-server n'ouvre le port qu'une fois le modèle chargé (environ une minute) : tant que
        # le lanceur lancé par l'interface vit et que rien n'écoute, le modèle est en chargement.
        loading = launcher_alive() is not None
        return Probe(
            False,
            f"llama-server {state} ({base_url})",
            {"speed": last_llm_speed(), "listening": listening, "loading": loading},
        )
    props = _get_json(f"{base_url}/props") or {}
    model_path = props.get("model_path") or ""
    n_ctx = (props.get("default_generation_settings") or {}).get("n_ctx") or props.get("n_ctx")
    metrics = live_metrics(base_url)
    return Probe(
        True,
        "en ligne",
        {
            "url": base_url,
            "model": Path(model_path).name if model_path else None,
            "n_ctx": n_ctx,
            "metrics": metrics,
            # repli : journal, si /metrics est absent ou sans génération depuis le démarrage
            "speed": None if metrics and metrics["tg"] else last_llm_speed(),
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
            "last_up": m.get("LastUp") or None,  # ISO brut, formaté par le gabarit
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


def collected_at() -> datetime:
    return datetime.now()


# ---------- démarrer / arrêter llama-server ----------
#
# L'arrêt ne vise JAMAIS un nom d'image (pas de « taskkill /IM ») : seulement le PID du processus
# qui écoute sur le port configuré, après vérification que ce PID est bien llama-server.exe.


@dataclass
class LlamaProcess:
    pid: int
    image: str | None
    parent_pid: int | None
    by_ui: bool
    model: str | None = None
    started_at: str | None = None
    others: tuple[int, ...] = ()  # autres processus qui écoutent aussi sur le même port


def parse_netstat_listeners(text: str, port: int) -> list[int]:
    """PID des sockets TCP en écoute sur ``port`` (sortie de ``netstat -ano -p TCP``)."""
    pids: list[int] = []
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 5 or cols[0].upper() != "TCP" or cols[3].upper() != "LISTENING":
            continue
        if cols[1].rsplit(":", 1)[-1] == str(port) and cols[4].isdigit():
            pid = int(cols[4])
            if pid not in pids:
                pids.append(pid)
    return pids


def listener_pids(port: int = LLAMA_PORT) -> list[int]:
    res = _run(["netstat", "-ano", "-p", "TCP"], timeout=10)
    if res is None or res.returncode != 0:
        return []
    return parse_netstat_listeners(res.stdout, port)


def listener_pid(port: int = LLAMA_PORT) -> int | None:
    pids = listener_pids(port)
    return pids[0] if pids else None


def process_image(pid: int) -> str | None:
    res = _run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"])
    if res is None or res.returncode != 0:
        return None
    first = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
    if not first.startswith('"'):
        return None  # « INFO: aucune tâche… »
    return first.split('","', 1)[0].strip('"')


def parent_pid(pid: int) -> int | None:
    query = f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').ParentProcessId"
    res = _run(["powershell", "-NoProfile", "-Command", query], timeout=15)
    if res is None or res.returncode != 0:
        return None
    out = res.stdout.strip()
    return int(out) if out.isdigit() else None


def _read_state(path: Path | None = None) -> dict[str, Any]:
    path = path or LLAMA_UI_STATE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(data: dict[str, Any] | None, path: Path | None = None) -> None:
    path = path or LLAMA_UI_STATE
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8", newline="\n")


def launcher_alive() -> int | None:
    """PID du lanceur démarré par l'interface s'il vit encore (PowerShell), sinon None.

    Le lanceur reste en vie tant que son llama-server tourne : s'il vit sans port ouvert,
    le modèle est en cours de chargement.
    """
    pid = _read_state().get("launcher_pid")
    if not isinstance(pid, int):
        return None
    image = (process_image(pid) or "").lower()
    return pid if image in LAUNCHER_IMAGES else None


def find_llama(port: int = LLAMA_PORT) -> LlamaProcess | None:
    """Processus qui écoute sur ``port`` ; ``by_ui`` si son parent est le lanceur de l'interface."""
    pids = listener_pids(port)
    if not pids:
        return None
    pid = pids[0]
    ppid = parent_pid(pid)
    state = _read_state()
    by_ui = bool(state) and ppid is not None and ppid == state.get("launcher_pid")
    return LlamaProcess(
        pid=pid,
        image=process_image(pid),
        parent_pid=ppid,
        by_ui=by_ui,
        model=state.get("model") if by_ui else None,
        started_at=state.get("started_at") if by_ui else None,
        others=tuple(pids[1:]),
    )


def start_llama(model: str) -> Probe:
    """Lance ``scripts/llama-server.ps1 -Model <model> -Metrics`` détaché, sur 127.0.0.1.

    Un seul lancement à la fois : refusé si un serveur répond, si un processus écoute déjà sur le
    port, ou si un lanceur de l'interface est encore en train de charger un modèle.
    """
    if model not in LLAMA_MODELS:
        return Probe(False, f"modèle inconnu : {model}")
    if sys.platform != "win32":
        return Probe(False, "démarrage pris en charge sous Windows uniquement")
    with _START_LOCK:
        if probe_llama().ok:
            return Probe(False, f"llama-server répond déjà sur 127.0.0.1:{LLAMA_PORT}")
        launcher = launcher_alive()
        if launcher is not None:
            return Probe(
                False,
                f"un lancement est déjà en cours (PID {launcher}) : le modèle se charge, "
                "patientez environ une minute",
            )
        if listener_pids(LLAMA_PORT):
            return Probe(False, f"un processus écoute déjà sur le port {LLAMA_PORT}")
        script = REPO_ROOT / "scripts" / "llama-server.ps1"
        LLAMA_UI_LOG.parent.mkdir(parents=True, exist_ok=True)
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | _NO_WINDOW
        cmd = ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script)]
        # Dossier de données passé explicitement : le PATH hérité de « uv run » (venv sans uv)
        # empêcherait le script de le résoudre lui-même.
        cmd += ["-Model", model, "-Port", str(LLAMA_PORT), "-Metrics", "-DataDir", str(DATA_DIR)]
        with LLAMA_UI_LOG.open("ab") as log:
            proc = subprocess.Popen(
                cmd,
                cwd=REPO_ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
            )
        # État enregistré immédiatement : c'est lui qui bloque un second lancement.
        _write_state(
            {
                "launcher_pid": proc.pid,
                "model": model,
                "started_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        try:  # un lanceur qui meurt aussitôt (script en erreur) ne doit pas passer pour un succès
            rc = proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            rc = None
        if rc is not None:
            _write_state(None)
            tail = LLAMA_UI_LOG.read_bytes()[-600:].decode("cp1252", errors="replace").strip()
            return Probe(False, f"le script de lancement s'est arrêté (code {rc}) : {tail}")
    return Probe(
        True,
        f"Démarrage du modèle {model} demandé (avec /metrics). Le chargement prend environ une "
        f"minute ; journal : {LLAMA_UI_LOG}",
    )


def stop_llama(pid: int, port: int = LLAMA_PORT) -> Probe:
    """Arrête le seul processus ``pid``, s'il écoute toujours sur ``port`` et est llama-server."""
    if sys.platform != "win32":
        return Probe(False, "arrêt pris en charge sous Windows uniquement")
    proc = find_llama(port)
    if proc is None:
        return Probe(False, f"aucun processus n'écoute sur le port {port} : rien n'est arrêté")
    if proc.pid != pid:
        return Probe(
            False,
            f"le processus du port {port} a changé (confirmé : PID {pid}, actuel : PID {proc.pid})"
            " : rien n'est arrêté, recommencer",
        )
    if (proc.image or "").lower() != LLAMA_IMAGE:
        return Probe(
            False,
            f"le PID {pid} du port {port} n'est pas {LLAMA_IMAGE} ({proc.image or 'inconnu'})"
            " : rien n'est arrêté",
        )
    res = _run(["taskkill", "/PID", str(pid), "/F"], timeout=15)
    if res is None or res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()[:200] if res else "taskkill indisponible"
        return Probe(False, f"échec de l'arrêt du PID {pid} : {detail}")
    if proc.by_ui:
        _write_state(None)
    return Probe(True, f"llama-server (PID {pid}, port {port}) arrêté")
