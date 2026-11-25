"""E4 : run de nuit A0 (mini-swe-agent) contre A1 (pipeline autodebug) sur eval/sets/tuning.txt.

Pour chaque tâche (une à la fois) :
  1. image : pull si absente (la suivante est préchargée en arrière-plan) ;
  2. harnais (E1) : conteneur propre, installation de la spécification, contrôle « patch de
     référence résolu » et « patch vide non résolu ». Référence non résolue = environnement
     invalide : les agents ne tournent pas (aucun verdict possible) ;
  3. A0 puis A1, chacun dans un sous-processus et son propre conteneur (mem_limit 3 Go, réseau
     coupé après l'installation), 20 min de budget agent (installation non comprise) ;
  4. le harnais évalue le patch de chaque agent (patch + test_patch ; FAIL_TO_PASS et
     PASS_TO_PASS) ; mesures de localisation (fichier, fonction) d'A1 et de BM25 ;
  5. suppression de l'image et de la copie hôte.

Anti-fuite : les sous-processus agents ne reçoivent que ``agent_view`` (task_spec.py). Le patch
de référence, test_patch et les listes de tests ne sont lus que par ce processus parent (harnais
et mesures), jamais transmis à un agent.

Checkpoint : eval/results/tuning_a0_a1/<tâche>.json (une tâche terminée = un fichier). La reprise
saute les tâches terminées. Arrêt propre à l'échéance (``--stop-at``, défaut 08:00) : la tâche en
cours est interrompue (non comptée, refaite à la reprise), puis le rapport est écrit.

Contexte 16k : si la RAM libre passe sous 500 Mo avant un agent, llama-server est relancé avec
un contexte de 16 384 jetons (consigné dans le checkpoint).

Usage : uv run python -m eval.e4_night [--only ID ...] [--stop-at "AAAA-MM-JJ HH:MM"]
        uv run python -m eval.e4_night --child a0|a1 ID     (interne)
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SET_FILE = ROOT / "eval" / "sets" / "tuning.txt"
OUT_DIR = ROOT / "eval" / "results" / "tuning_a0_a1"
# Ensembles lançables (--ensemble) : fichier de tâches et dossier des checkpoints.
ENSEMBLES = {
    "tuning": (SET_FILE, OUT_DIR),
    "dev_easy": (
        ROOT / "eval" / "sets" / "dev_easy.txt",
        ROOT / "eval" / "results" / "dev_easy",
    ),
    # Évaluation finale (80 tâches) et ablation réduite (--limite 30) : ensembles fixés par le
    # chef de projet le 25/11/2026 ; agent gelé (tag gel-agent).
    "final": (ROOT / "eval" / "sets" / "final.txt", ROOT / "eval" / "results" / "final"),
    "ablation": (
        ROOT / "eval" / "sets" / "ablation.txt",
        ROOT / "eval" / "results" / "ablation30",
    ),
}
ENSEMBLE = "tuning"
LOC = "complete"  # --loc : localisation d'A1 (complete | bm25, ablation)
LIMITE: int | None = None  # --limite N : N premières tâches de l'ensemble (ordre du fichier)
F3 = "toutes"  # --f3 : fonctionnalités F3 de A1 (toutes | aucune | secours,fenetres,repro)


def out_dir_for(ensemble: str, f3: str, loc: str = "complete") -> Path:
    """Dossier des checkpoints : une configuration F3 = un dossier (nuits comparables)."""
    if ensemble == "dev_easy":
        return ROOT / "eval" / "results" / f"dev_easy_f3_{f3.replace(',', '+')}"
    if ensemble == "ablation":  # une variante de localisation = un dossier
        return ROOT / "eval" / "results" / f"ablation30_loc_{loc}"
    return ENSEMBLES[ensemble][1]


AGENTS = ("a0", "a1")  # --agents ; A1 = pipeline autodebug (avec F3), A0 = baseline
KEEP_IMAGES_GO = 100  # une image n'est supprimée que si l'espace libre passe sous ce seuil
DISK_STOP_GO = 30  # garde-fou : arrêt propre sous ce seuil
WORK = ROOT / "data" / "e4"
AGENT_S = 1200  # budget par agent et par tâche
INSTALL_MAX_S = 1800
MEM_LIMIT = "3g"
RAM_MIN_MB = 500
CTX_LOW = 16384
LLAMA_URL = "http://127.0.0.1:8080/health"
PROPS_URL = "http://127.0.0.1:8080/props"
CTX_FIXE: int | None = None  # --ctx-fixe : un seul contexte, aucun repli (final, ablation)


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    with open(WORK / "e4.log", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def free_go() -> float:
    return shutil.disk_usage(ROOT.anchor or str(ROOT)).free / 1e9


def slug(iid: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", iid.lower())[:50]


def client():
    import docker

    from autodebug.sandbox_podman import PIPE

    return docker.DockerClient(base_url=PIPE, timeout=3600)


def image_of(task: dict) -> str:
    return f"{task['docker_image']}:latest"


# ---------------------------------------------------------------- enfants (agents)


def child_a0(iid: str) -> int:
    from eval.a0_minisweagent import run_a0
    from eval.swe_harness import load_task

    from autodebug.podman_task import TaskContainer

    task = load_task(iid)
    out: dict[str, Any] = {"agent": "A0"}
    tc = TaskContainer(
        image_of(task),
        client(),
        task["install_config"],
        requirements=task.get("requirements"),
        mem_limit=MEM_LIMIT,
        name=f"e4-a0-{slug(iid)}",
    )
    try:
        t0 = time.perf_counter()
        out["install_rc"] = tc.install()
        out["install_s"] = round(time.perf_counter() - t0, 1)
        out["reseau_coupe"] = tc.network_cut
        (WORK / f"{iid}.a0.start").write_text(str(time.time()), encoding="utf-8")
        t1 = time.perf_counter()
        try:
            res = run_a0(tc.sb, task, wall_time_s=AGENT_S)  # agent_view appliqué dans run_a0
            out.update(res)
        except Exception as exc:  # erreur de l'agent : consignée, diff récupéré quand même
            from eval.a0_minisweagent import agent_diff

            out["erreur"] = f"{type(exc).__name__}: {str(exc)[:300]}"
            with contextlib.suppress(Exception):
                out["diff"] = agent_diff(tc.sb)
        out["agent_s"] = round(time.perf_counter() - t1, 1)
    finally:
        (WORK / f"{iid}.a0.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )
        tc.close()
    return 0


def child_a1(iid: str) -> int:
    from eval.swe_harness import load_task

    from autodebug.llm import LLMClient, LLMConfig
    from autodebug.localize import bm25_ranking
    from autodebug.pipeline import run_case
    from autodebug.podman_task import TaskContainer, copy_repo_to_host
    from autodebug.task_spec import agent_view

    task = load_task(iid)
    view = agent_view(task)  # garde-fou : seuls les champs autorisés vont au pipeline
    cl = client()
    host = WORK / "repos" / iid
    if host.exists():
        shutil.rmtree(host, ignore_errors=True)
    out: dict[str, Any] = {"agent": "A1"}
    t0 = time.perf_counter()
    copy_repo_to_host(image_of(task), cl, host)
    out["copie_s"] = round(time.perf_counter() - t0, 1)
    issue_file = WORK / f"{iid}.issue.txt"
    issue_file.write_text(view["problem_statement"] or "", encoding="utf-8", newline="\n")
    tc = TaskContainer(
        image_of(task),
        cl,
        task["install_config"],
        requirements=task.get("requirements"),
        mem_limit=MEM_LIMIT,
        name=f"e4-a1-{slug(iid)}",
    )
    try:
        t1 = time.perf_counter()
        out["install_rc"] = tc.install(extra_pip=("coverage",))
        out["install_s"] = round(time.perf_counter() - t1, 1)
        out["reseau_coupe"] = tc.network_cut
        (WORK / f"{iid}.a1.start").write_text(str(time.time()), encoding="utf-8")
        llm = LLMClient(
            LLMConfig(model="qwen3.5-9b", max_tokens=1500),
            log_path=WORK / "a1_journal.jsonl",
        )
        t2 = time.perf_counter()
        steps = None
        try:
            final, steps = run_case(
                host,
                llm,
                repo=host,
                issue_file=issue_file,
                sandbox_factory=tc.factory,
                f3=os.environ.get("AUTODEBUG_F3", "toutes"),
                loc=os.environ.get("AUTODEBUG_LOC", "complete"),
            )
            selected = final.get("selected")
            patch = next((p for p in final.get("patches", []) if p["name"] == selected), None)
            out.update(
                graph_status=final.get("status"),
                reproduit=bool(final.get("repro_ok")),
                candidats=[f"{c['file']}::{c['symbol']}" for c in final.get("candidates", [])],
                cause=final.get("root_cause"),
                patch_selectionne=selected,
                statut_patch=final.get("statut_patch"),
                edits=patch["edits"] if patch else None,
                validations=final.get("validations"),
                journal=final.get("log", []),
            )
        except Exception as exc:
            out["erreur"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        if steps is not None:
            out["essais_repro"] = steps.repro_tries
            out["evenements"] = steps.events[-40:]
            out["tests_regression"] = steps.regression_tests
            out["durees_etapes"] = {k: round(v, 1) for k, v in steps.timings.per_step.items()}
            if steps.idx is not None:
                out["bm25_top"] = bm25_ranking(steps.idx, view["problem_statement"] or "", k=5)
        out["agent_s"] = round(time.perf_counter() - t2, 1)
    finally:
        (WORK / f"{iid}.a1.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1, default=str),
            encoding="utf-8",
            newline="\n",
        )
        tc.close()
    return 0


# ---------------------------------------------------------------- parent


def free_ram_mb() -> int:
    """RAM physique libre (Mo), via l'API Windows."""
    import ctypes

    class MemStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    st = MemStatus()
    st.dwLength = ctypes.sizeof(MemStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return int(st.ullAvailPhys / 2**20)


def llama_ok() -> bool:
    import urllib.request

    try:
        with urllib.request.urlopen(LLAMA_URL, timeout=5) as r:
            return b'"ok"' in r.read()
    except Exception:
        return False


def llama_ctx(essais: int = 3) -> int | None:
    """Contexte réellement servi (/props), None si le serveur ne répond pas."""
    import urllib.request

    for n in range(essais):
        try:
            with urllib.request.urlopen(PROPS_URL, timeout=10) as r:
                return int(json.load(r)["default_generation_settings"]["n_ctx"])
        except Exception:
            if n + 1 < essais:
                time.sleep(5)
    return None


class Llama:
    """Suivi de llama-server : relance en contexte 16k si la RAM libre passe sous 500 Mo, sauf
    contexte fixé (``CTX_FIXE``) : alors toujours ce contexte, aucun repli."""

    def __init__(self) -> None:
        self.ctx_low = False

    def restart(self, ctx: int) -> None:
        subprocess.run(
            ["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, check=False
        )
        time.sleep(3)
        subprocess.Popen(
            [
                "powershell",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ROOT / "scripts" / "llama-server.ps1"),
                "-Model",
                "9b",
                "-Ctx",
                str(ctx),
            ],
            stdout=open(WORK / f"llama_{ctx}.out", "w", encoding="utf-8"),  # noqa: SIM115
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for _ in range(60):
            time.sleep(5)
            if llama_ok():
                return
        raise RuntimeError("llama-server ne redémarre pas")

    def preparer(self) -> None:
        """Avant la première tâche d'un run à contexte fixé (pas un incident)."""
        if CTX_FIXE and llama_ctx() != CTX_FIXE:
            log(f"llama-server mis en contexte {CTX_FIXE} avant la première tâche")
            self.restart(CTX_FIXE)

    def ensure(self) -> dict:
        ram = free_ram_mb()
        if CTX_FIXE:
            ctx = llama_ctx()
            if ctx != CTX_FIXE:
                etat = "injoignable" if ctx is None else f"en contexte {ctx}"
                log(f"INCIDENT llama-server {etat} (RAM libre {ram} Mo) : relance en {CTX_FIXE}")
                self.restart(CTX_FIXE)
                if llama_ctx() != CTX_FIXE:
                    raise RuntimeError(f"llama-server ne sert pas le contexte {CTX_FIXE}")
            return {"ram_libre_mo": ram, "contexte": CTX_FIXE}
        if ram < RAM_MIN_MB and not self.ctx_low:
            log(f"RAM libre {ram} Mo < {RAM_MIN_MB} : llama-server relancé en contexte {CTX_LOW}")
            self.restart(CTX_LOW)
            self.ctx_low = True
        elif not llama_ok():
            log(f"llama-server injoignable (RAM libre {ram} Mo) : relance")
            self.restart(CTX_LOW if self.ctx_low else 32768)
        return {"ram_libre_mo": ram, "contexte": CTX_LOW if self.ctx_low else 32768}


def remove_container(cl, name: str) -> None:
    with contextlib.suppress(Exception):
        cl.containers.get(name).remove(force=True)


def run_child(kind: str, iid: str, deadline: dt.datetime) -> dict:
    """Lance l'agent dans un sous-processus ; l'arrête à 20 min d'agent ou à l'échéance."""
    for suffix in ("start", "json"):
        (WORK / f"{iid}.{kind}.{suffix}").unlink(missing_ok=True)
    logf = open(WORK / f"{iid}.{kind}.log", "w", encoding="utf-8")  # noqa: SIM115
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "eval.e4_night", "--child", kind, iid],
        cwd=ROOT,
        stdout=logf,
        stderr=subprocess.STDOUT,
        env=env,
    )
    t0 = time.time()
    killed = None
    while proc.poll() is None:
        time.sleep(5)
        start_file = WORK / f"{iid}.{kind}.start"
        now = time.time()
        if start_file.exists():
            agent_t0 = float(start_file.read_text(encoding="utf-8"))
            if now - agent_t0 > AGENT_S + 120:  # marge : dernier appel LLM / commande en cours
                killed = "budget agent (20 min) dépassé"
        elif now - t0 > INSTALL_MAX_S + 600:
            killed = "installation trop longue"
        if dt.datetime.now() >= deadline:
            killed = "échéance du run"
        if killed:
            proc.kill()
            break
    proc.wait()
    logf.close()
    res_file = WORK / f"{iid}.{kind}.json"
    out = json.loads(res_file.read_text(encoding="utf-8")) if res_file.exists() else {}
    out["duree_totale_s"] = round(time.time() - t0, 1)
    out["rc_processus"] = proc.returncode
    if killed:
        out["arrete"] = killed
    return out


def recover_a0_diff(cl, iid: str) -> str | None:
    """A0 arrêté de force : récupère le diff de son conteneur avant de le supprimer."""
    from autodebug.sandbox_podman import ENV_PREFIX

    try:
        c = cl.containers.get(f"e4-a0-{slug(iid)}")
        cmd = ENV_PREFIX.format(wd="/testbed") + (
            "git add -A && git -c core.autocrlf=false diff --cached -- . ':(exclude)*.egg-info'"
        )
        res = c.exec_run(["bash", "-lc", cmd], demux=True)
        return (res.output[0] or b"").decode("utf-8", "replace")
    except Exception:
        return None


def changed_old_lines(patch: str) -> dict[str, set[int]]:
    """Lignes modifiées (côté ancien fichier) par fichier, d'après le diff de référence."""
    out: dict[str, set[int]] = {}
    cur = None
    old_ln = 0
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            m = re.match(r"diff --git a/(\S+) b/", line)
            cur = m.group(1) if m else None
            continue
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@", line)
        if m:
            old_ln = int(m.group(1))
            continue
        if cur is None or line.startswith(("---", "+++")):
            continue
        if line.startswith("-"):
            out.setdefault(cur, set()).add(old_ln)
            old_ln += 1
        elif line.startswith("+"):
            out.setdefault(cur, set()).add(max(old_ln - 1, 1))  # insertion : ligne précédente
        else:
            old_ln += 1
    return out


def gold_symbols(idx, patch: str) -> set[str]:
    """Fonctions/méthodes (les plus internes) qui contiennent une ligne modifiée."""
    gold: set[str] = set()
    lines = changed_old_lines(patch)
    by_file: dict[str, list] = {}
    for sym in idx.symbols.values():
        if sym.kind in ("function", "method"):
            by_file.setdefault(sym.file, []).append(sym)
    for f, lns in lines.items():
        for ln in lns:
            inside = [s for s in by_file.get(f, []) if s.start_line <= ln <= s.end_line]
            if inside:
                gold.add(min(inside, key=lambda s: s.end_line - s.start_line).id)
    return gold


def loc_metrics(iid: str, task: dict, a1: dict) -> dict:
    """Acc@5 fichier et fonction : A1 (candidats du pipeline) et BM25 seul (même index)."""
    from eval.localize_bm25 import file_ranking, gold_files

    from autodebug.indexer.repo_index import RepoIndex
    from autodebug.localize import bm25_ranking

    host = WORK / "repos" / iid
    if not host.exists():
        return {"mesure": "non mesuré (copie hôte absente)"}
    idx = RepoIndex(host, exclude_tests=True)
    idx.build()
    issue = task["problem_statement"] or ""
    gfiles = gold_files(task["patch"])
    gsyms = gold_symbols(idx, task["patch"])
    ranks = file_ranking(idx, issue)
    bm25_files_ok = any(ranks.get(g, 99) <= 5 for g in gfiles)
    bm25_syms = bm25_ranking(idx, issue, k=5)
    cands = a1.get("candidats") or []
    a1_files: list[str] = []
    for c in cands:
        f = c.split("::", 1)[0]
        if f not in a1_files:
            a1_files.append(f)
    return {
        "fichiers_or": gfiles,
        "fonctions_or": sorted(gsyms),
        "a1_acc5_fichier": any(f in gfiles for f in a1_files[:5]) if cands else False,
        "a1_acc5_fonction": any(c in gsyms for c in cands[:5]) if cands and gsyms else False,
        "bm25_acc5_fichier": bm25_files_ok,
        "bm25_acc5_fonction": any(s in gsyms for s in bm25_syms) if gsyms else False,
        "a1_candidats_disponibles": bool(cands),
    }


def first_cause_a1(rec: dict) -> str:
    """Première cause d'échec d'A1 (ordre du pipeline)."""
    a1 = rec.get("a1") or {}
    if rec.get("env_invalide"):
        return "environnement invalide (référence non résolue)"
    if a1.get("install_rc") not in (0, None):
        return "installation échouée"
    if rec.get("eval_a1", {}).get("resolu"):
        return "résolu"
    if rec.get("eval_a1", {}).get("resolu_ajuste"):
        return "résolu (règle ajustée seulement)"
    if a1 and a1.get("install_rc") is None and a1.get("rc_processus") not in (0, None):
        return "erreur d'infrastructure (processus A1 interrompu sans résultat)"
    if a1.get("arrete"):
        return f"arrêt : {a1['arrete']}"
    if a1.get("erreur"):
        return f"erreur : {a1['erreur'][:80]}"
    if not a1.get("reproduit"):
        return "reproduction échouée (aucun test valide en 3 essais)"
    loc = rec.get("localisation") or {}
    if loc.get("a1_candidats_disponibles") and not loc.get("a1_acc5_fichier"):
        return "localisation ratée (fichier de référence hors top-5)"
    if not a1.get("patch_selectionne"):
        return "aucun patch validé (reproduction + régression)"
    ev = rec.get("eval_a1") or {}
    if ev.get("patch_agent_rc") not in (0, None):
        return "patch non applicable dans le harnais"
    return "patch retenu mais tests cachés en échec (FAIL_TO_PASS / PASS_TO_PASS)"


def motif_incident(kind: str, res: dict) -> str | None:
    """Agent interrompu par l'infrastructure (à relancer une fois), sinon None."""
    if CTX_FIXE and llama_ctx() != CTX_FIXE:
        return "llama-server tombé pendant l'agent"
    if res.get("rc_processus") not in (0, None) and not res.get("arrete"):
        return "processus de l'agent interrompu (code non nul)"
    return None


def lancer_agent(kind: str, iid: str, deadline: dt.datetime, llama, cl) -> tuple[dict, dict]:
    """Lance l'agent, avec UNE reprise après incident d'infrastructure."""
    premier = None
    for essai in (1, 2):
        remove_container(cl, f"e4-{kind}-{slug(iid)}")
        info = llama.ensure()
        log(f"{iid} : {kind.upper()} (RAM libre {info['ram_libre_mo']} Mo)")
        res = run_child(kind, iid, deadline)
        if kind == "a0" and res.get("arrete") and not res.get("diff"):
            res["diff"] = recover_a0_diff(cl, iid)
        remove_container(cl, f"e4-{kind}-{slug(iid)}")
        motif = motif_incident(kind, res)
        if motif is None:
            break
        premier = premier or motif
        suite = "reprise après incident" if essai == 1 else "second échec"
        log(f"INCIDENT {iid} : {kind.upper()}, {motif} ({suite})")
    if premier:
        res["reprise_apres_incident"] = premier
    if motif:
        res["erreur_infra"] = f"{kind.upper()} : {motif} (deux essais)"
    return res, info


class Prefetch:
    """Précharge l'image de la tâche suivante en arrière-plan."""

    def __init__(self) -> None:
        self.thread: threading.Thread | None = None
        self.result: dict[str, Any] = {}

    def start(self, repo: str) -> None:
        from autodebug.sandbox_podman import pull_image

        def go() -> None:
            try:
                self.result[repo] = pull_image(repo)
            except Exception as exc:
                self.result[repo] = f"échec : {str(exc)[:120]}"

        self.thread = threading.Thread(target=go, daemon=True)
        self.thread.start()

    def wait(self) -> None:
        if self.thread is not None:
            self.thread.join()


def has_image(cl, image: str) -> bool:
    try:
        cl.images.get(image)
        return True
    except Exception:
        return False


def controle_environnement(h, task: dict) -> tuple[dict[str, Any], list[str]]:
    """Contrôle sans LLM : patch de référence puis patch vide. Renvoie (champs du checkpoint,
    PASS_TO_PASS en échec avec la référence).

    Tâche VALIDE (chef de projet, 25/11/2026) : tous les FAIL_TO_PASS passent avec le patch de
    référence ET aucun ne passe sans patch. Sinon un environnement cassé (ou un test qui passe
    déjà) serait compté contre les agents : la tâche est exclue.
    """
    from eval.swe_harness import resolu_ajuste

    ref = h.evaluate(task["patch"])
    vide = h.evaluate("")
    exclus = list(ref.get("p2p_echecs_tous") or [])
    ref_f2p_ok = (
        bool(ref.get("f2p_total"))
        and ref.get("f2p_passent") == ref.get("f2p_total")
        and not ref.get("timed_out")
    )
    controle = {
        "reference_resolu": bool(ref.get("resolu")),
        "vide_resolu": bool(vide.get("resolu")),
        "vide_resolu_ajuste": resolu_ajuste(vide, exclus),
        # aucun statut lu sans patch (ex. import d'un symbole absent) = FAIL_TO_PASS en échec
        "vide_f2p_passent": int(vide.get("f2p_passent") or 0),
        "p2p_exclus": exclus[:50],
        "n_p2p_exclus": len(exclus),
        "reference_detail": {
            k: ref.get(k)
            for k in ("raison", "f2p_passent", "f2p_total", "p2p_passent", "p2p_total")
        },
    }
    if ref.get("sortie_fin"):
        controle["reference_sortie_fin"] = ref["sortie_fin"]
    # Strict : en plus, la référence passe aussi tous les PASS_TO_PASS. Ajusté : les P2P en
    # échec avec la référence sont exclus.
    invalide = not ref_f2p_ok or controle["vide_f2p_passent"] > 0
    champs = {
        "controle": controle,
        "env_strict_valide": not invalide and bool(ref.get("resolu")),
        "env_invalide": invalide,
    }
    return champs, exclus


def run_task(iid: str, deadline: dt.datetime, llama: Llama, prefetch: Prefetch, nxt: str | None):
    from eval.swe_harness import SpecHarness, load_task, resolu_ajuste

    from autodebug.sandbox import Edit
    from autodebug.sandbox_podman import PodmanSandbox, pull_image

    cl = client()
    task = load_task(iid)
    image = image_of(task)
    rec: dict[str, Any] = {"instance_id": iid, "debut": dt.datetime.now().isoformat("T", "seconds")}
    t0 = time.perf_counter()
    prefetch.wait()
    if has_image(cl, image):
        rec["pull_s"] = prefetch.result.get(task["docker_image"], 0.0)
    else:
        rec["pull_s"] = pull_image(task["docker_image"])
    if nxt:
        nt = load_task(nxt)
        if not has_image(cl, image_of(nt)):
            prefetch.start(nt["docker_image"])
    hname = f"e4-h-{slug(iid)}"
    remove_container(cl, hname)
    hsb = PodmanSandbox(image, client=cl, name=hname, network="bridge", mem_limit=MEM_LIMIT)
    try:
        h = SpecHarness(hsb, task)
        t1 = time.perf_counter()
        rec["harnais_install_rc"] = h.setup()
        rec["harnais_install_s"] = round(time.perf_counter() - t1, 1)
        if rec["harnais_install_rc"]:  # diagnostic : fin du journal d'installation (F4)
            rec["harnais_install_tail"] = getattr(h, "install_tail", "")
        if h.install_note:
            rec["harnais_install_note"] = h.install_note
        champs, exclus = controle_environnement(h, task)
        rec.update(champs)
        if rec["env_invalide"]:
            log(
                f"{iid} : environnement invalide (référence "
                f"{rec['controle']['reference_resolu']}, "
                f"vide {rec['controle']['vide_resolu']}) ; agents non lancés"
            )
        else:
            for kind in AGENTS:
                if dt.datetime.now() >= deadline:
                    rec["interrompu"] = True
                    return rec
                res, rec[f"llm_{kind}"] = lancer_agent(kind, iid, deadline, llama, cl)
                if res.get("erreur_infra"):  # tâche marquée, exclue ; la file continue
                    rec.update(erreur_infra=res["erreur_infra"], env_invalide=True)
                rec[kind] = res
                if res.get("arrete") == "échéance du run":
                    rec["interrompu"] = True
                    return rec
                log(
                    f"{iid} : {kind.upper()} fini en {res.get('duree_totale_s')} s "
                    f"({res.get('arrete') or res.get('exit_status') or res.get('graph_status')})"
                )
            # Pas de strip() : un patch sans saut de ligne final est « corrompu » pour git apply
            # (défaut de la nuit du 22/11 : toutes les évaluations d'A0 étaient faussées).
            if "a0" in AGENTS:
                a0_diff = rec["a0"].get("diff") or ""
                rec["eval_a0"] = (
                    h.evaluate(a0_diff)
                    if a0_diff.strip()
                    else {"resolu": False, "raison": "aucun diff"}
                )
            if "a1" in AGENTS:
                edits = rec["a1"].get("edits")
                if edits:
                    rec["eval_a1"] = h.evaluate(agent_edits=[Edit(*e) for e in edits])
                else:
                    rec["eval_a1"] = {"resolu": False, "raison": "aucun patch retenu"}
            for k in ("eval_a0", "eval_a1"):  # le détail des tests reste dans le harnais
                if k not in rec:
                    continue
                rec[k]["resolu_ajuste"] = resolu_ajuste(rec[k], exclus)
                rec[k].pop("f2p_detail", None)
                rec[k].pop("p2p_echecs_tous", None)
            if "a1" in AGENTS:
                try:
                    rec["localisation"] = loc_metrics(iid, task, rec["a1"])
                except Exception as exc:
                    rec["localisation"] = {"mesure": f"non mesuré ({str(exc)[:120]})"}
    finally:
        hsb.close()
    rec["cause_a1"] = first_cause_a1(rec) if "a1" in AGENTS else "A1 non lancé"
    rec["duree_tache_s"] = round(time.perf_counter() - t0, 1)
    rec["agents"] = list(AGENTS)
    rec["f3"] = F3
    rec["loc"] = LOC
    rec["libre_go_apres"] = round(free_go(), 1)
    if free_go() < KEEP_IMAGES_GO:  # images gardées tant que l'espace libre le permet
        with contextlib.suppress(Exception):
            cl.images.remove(image, force=True)
    shutil.rmtree(WORK / "repos" / iid, ignore_errors=True)
    return rec


def tache_avec_reprise(calcul, iid: str, pause_s: float = 30.0) -> dict:
    """Erreur d'infrastructure sur une tâche (pull, conteneur, API) : une seule nouvelle
    tentative, puis la tâche est marquée « erreur d'infrastructure » et la file continue."""
    erreur = ""
    for essai in (1, 2):
        try:
            rec = calcul()
            if erreur:
                rec["reprise_apres_incident"] = erreur
            return rec
        except Exception as exc:
            erreur = f"{type(exc).__name__}: {str(exc)[:300]}"
            log(f"{iid} : erreur d'infrastructure (essai {essai}/2) {erreur[:200]}")
            if essai == 1:
                time.sleep(pause_s)
    return {
        "instance_id": iid,
        "erreur_infra": erreur,
        "env_invalide": True,
        "cause_a1": "erreur d'infrastructure du run",
    }


def parent(only: list[str] | None, stop_at: dt.datetime) -> int:
    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    if LIMITE:
        ids = ids[:LIMITE]
    if only:
        ids = [i for i in ids if i in only]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    todo = [i for i in ids if not (OUT_DIR / f"{i}.json").exists()]
    # Images déjà présentes d'abord (aucun pull), puis l'ordre de tuning.txt.
    from eval.swe_harness import load_task

    hors = []  # tâches absentes de SWE-rebench (SWE-bench-Live) : harnais E1 non validé pour elles
    for i in list(todo):
        try:
            load_task(i)
        except KeyError:
            hors.append(i)
            todo.remove(i)
    if hors:
        log(f"{len(hors)} tâches hors SWE-rebench, non lancées : {', '.join(hors)}")
    cl = client()
    present = {i for i in todo if has_image(cl, image_of(load_task(i)))}
    todo = [i for i in todo if i in present] + [i for i in todo if i not in present]
    log(
        f"E4 : {len(ids) - len(todo)}/{len(ids)} tâches déjà faites ; {len(todo)} à faire ; "
        f"arrêt à {stop_at:%Y-%m-%d %H:%M}"
    )
    llama = Llama()
    if todo:
        llama.preparer()
    prefetch = Prefetch()
    durations: list[float] = []
    for n, iid in enumerate(todo, start=1):
        if dt.datetime.now() >= stop_at - dt.timedelta(minutes=5):
            log("échéance atteinte : arrêt avant la tâche suivante")
            break
        if free_go() < DISK_STOP_GO:
            log(f"GARDE-FOU DISQUE : {free_go():.1f} Go libres < {DISK_STOP_GO} Go, arrêt propre")
            break
        nxt = todo[n] if n < len(todo) else None
        log(f"[{n}/{len(todo)}] {iid}")
        rec = tache_avec_reprise(
            lambda i=iid, n_=nxt: run_task(i, stop_at, llama, prefetch, n_), iid
        )
        if rec.get("interrompu"):
            log(f"{iid} : interrompue par l'échéance (non comptée, à refaire à la reprise)")
            (WORK / f"{iid}.interrompu.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
            )
            break
        (OUT_DIR / f"{iid}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1, default=str),
            encoding="utf-8",
            newline="\n",
        )
        durations.append(rec.get("duree_tache_s") or 0.0)
        mean = sum(durations) / len(durations)
        rest = len(todo) - n
        log(
            f"[{n}/{len(todo)}] {iid} terminé en {rec.get('duree_tache_s')} s ; "
            f"A0 {rec.get('eval_a0', {}).get('resolu')} "
            f"A1 {rec.get('eval_a1', {}).get('resolu')} ; "
            f"cause A1 : {rec.get('cause_a1')} ; reste {rest} (~{rest * mean / 60:.0f} min)"
        )
    from eval.e4_report import main as report

    report(ENSEMBLE, F3, LOC)
    return 0


def main() -> int:
    global SET_FILE, OUT_DIR, ENSEMBLE, AGENTS, KEEP_IMAGES_GO, F3, LOC, LIMITE, CTX_FIXE
    ap = argparse.ArgumentParser()
    ap.add_argument("--child", nargs=2, metavar=("KIND", "ID"))
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--ensemble", choices=sorted(ENSEMBLES), default="tuning")
    ap.add_argument("--loc", choices=("complete", "bm25"), default="complete")
    ap.add_argument("--limite", type=int, default=None, help="N premières tâches de l'ensemble")
    ap.add_argument(
        "--ctx-fixe",
        type=int,
        default=None,
        help="contexte llama-server imposé, sans repli (final, ablation : 32768)",
    )
    ap.add_argument(
        "--toujours-supprimer-images",
        action="store_true",
        help="supprime l'image de chaque tâche terminée (évaluation finale)",
    )
    ap.add_argument("--agents", default="a0,a1", help="a0, a1 ou a0,a1 (défaut)")
    ap.add_argument(
        "--f3",
        default="toutes",
        help="fonctionnalités F3 d'A1 : toutes (défaut), aucune, ou liste (secours,fenetres,repro)",
    )
    ap.add_argument(
        "--garder-images-go",
        type=int,
        default=KEEP_IMAGES_GO,
        help="images gardées tant que l'espace libre dépasse ce seuil (défaut 100 Go)",
    )
    today8 = dt.datetime.combine(dt.date.today(), dt.time(8, 0))
    if today8 < dt.datetime.now():
        today8 += dt.timedelta(days=1)
    ap.add_argument("--stop-at", default=today8.strftime("%Y-%m-%d %H:%M"))
    ap.add_argument(
        "--sans-arret", action="store_true", help="file d'attente continue : aucun arrêt horaire"
    )
    a = ap.parse_args()
    ENSEMBLE = a.ensemble
    CTX_FIXE = a.ctx_fixe
    from autodebug.pipeline import parse_f3

    parse_f3(a.f3)  # refuse tout de suite un nom de fonctionnalité inconnu
    F3 = a.f3
    os.environ["AUTODEBUG_F3"] = F3  # hérité par les processus enfants (A1)
    SET_FILE = ENSEMBLES[a.ensemble][0]
    LOC = a.loc
    os.environ["AUTODEBUG_LOC"] = LOC  # hérité par les processus enfants (A1)
    LIMITE = a.limite
    OUT_DIR = out_dir_for(a.ensemble, F3, LOC)
    AGENTS = tuple(x for x in a.agents.split(",") if x in {"a0", "a1"}) or ("a0", "a1")
    KEEP_IMAGES_GO = 10**9 if a.toujours_supprimer_images else a.garder_images_go
    if a.child:
        kind, iid = a.child
        WORK.mkdir(parents=True, exist_ok=True)
        return child_a0(iid) if kind == "a0" else child_a1(iid)
    stop_at = (
        dt.datetime(2099, 12, 31, 23, 59)
        if a.sans_arret
        else dt.datetime.strptime(a.stop_at, "%Y-%m-%d %H:%M")
    )
    return parent(a.only, stop_at)


if __name__ == "__main__":
    raise SystemExit(main())
