"""Diagnostic EXPLORATOIRE du final (26/11/2026), à partir des fichiers enregistrés.

    python -m eval.diagnostic_final extraire    # candidats et A0, sans Podman
    python -m eval.diagnostic_final rejouer     # Podman : tests avant patch, validation, oracle
    python -m eval.diagnostic_final rapport     # entonnoir et tableaux

Ne modifie ni l'agent ni les résultats du final. La note de l'oracle n'est jamais un « résolu
par A1 ».
"""

from __future__ import annotations

import collections
import datetime as dt
import glob
import json
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FINAL = ROOT / "eval" / "results" / "final"
OUT = ROOT / "eval" / "results" / "diagnostic_final"
REJEU = OUT / "rejeu"
JOURNAL = ROOT / "data" / "e4" / "a1_journal.jsonl"
PAUSE = ROOT / "data" / "PAUSE_AUTRE_AGENT"
TIMEOUT_S = 180.0  # délai des étapes d'A1 (RealSteps)
DISQUE_MIN_GO = 150.0


def lire(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def ecrire(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def records() -> list[dict]:
    return [lire(Path(f)) for f in sorted(glob.glob(str(FINAL / "*.json")))]


def quand(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s[:19])


def reponse(row: dict) -> dict:
    r = row["response"]
    return r if isinstance(r, dict) else json.loads(re.sub(r"^```\w*\n|\n```$", "", r.strip()))


# ---------------------------------------------------------------- extraction (sans Podman)


def extraire() -> None:
    lignes = [json.loads(x) for x in JOURNAL.read_text(encoding="utf-8").splitlines() if x]
    recs = [r for r in records() if not r.get("env_invalide")]
    taches = []
    for r in recs:
        a1 = r["a1"]
        if not a1.get("reproduit"):
            continue
        debut = quand(r["debut"])
        fin = debut + dt.timedelta(seconds=r["duree_tache_s"] + 30)
        fenetre = [x for x in lignes if debut <= quand(x["ts"]) <= fin]
        premier_explain = next(i for i, x in enumerate(fenetre) if x["node"] == "explain")
        repro = [x for x in fenetre[:premier_explain] if x["node"] == "reproduce" and x["ok"]]
        patchs = [x for x in fenetre if x["node"] == "generate_patches" and x["ok"]]
        if len(patchs) != 4:
            raise SystemExit(f"{r['instance_id']} : {len(patchs)} réponses de patch, 4 attendues")
        candidats = []
        for i, x in enumerate(patchs):
            tour, genre = i // 2, ("greedy", "sample")[i % 2]
            candidats.append(
                {"nom": f"{genre}-t{tour}", "tour": tour + 1, "edits": reponse(x)["edits"]}
            )
        # Contrôle : le dernier tour doit porter les noms des validations enregistrées.
        noms = [v["patch"] for v in a1["validations"]]
        if noms != [c["nom"] for c in candidats[2:]]:
            raise SystemExit(f"{r['instance_id']} : noms {noms} inattendus")
        test = reponse(repro[-1])
        taches.append(
            {
                "instance_id": r["instance_id"],
                "repro_file": test["file"],
                "repro_code": test["code"],
                "tests_regression": a1.get("tests_regression") or [],
                "validations_enregistrees": a1["validations"],
                "candidats": candidats,
            }
        )
    ecrire(OUT / "candidats.json", taches)
    n = sum(len(t["candidats"]) for t in taches)
    uniques = len(
        {(t["instance_id"], json.dumps(c["edits"])) for t in taches for c in t["candidats"]}
    )
    print(f"{len(taches)} tâches reproduites, {n} candidats, {uniques} distincts")
    ecrire(OUT / "a0.json", analyse_a0(recs))


def analyse_a0(recs: list[dict]) -> dict:
    from eval.e4_report import a0_mode

    def ligne(r: dict) -> dict:
        a0 = r["a0"]
        erreur = a0.get("erreur") or ""
        m = re.search(r"request \((\d+) tokens\)", erreur)
        return {
            "instance_id": r["instance_id"],
            "depassement": "ContextWindowExceededError" in erreur,
            "tokens_demandes": int(m.group(1)) if m else None,
            "sortie": a0.get("exit_status") or ("dépassement de contexte" if m else "autre"),
            "appels_modele": a0.get("n_appels_modele"),
            "agent_s": a0.get("agent_s"),
            "mode": a0_mode(r).split(" (")[0],
            "fichiers_diff": re.findall(r"^diff --git a/(\S+) b/", a0.get("diff") or "", re.M),
            "resolu": bool(r["eval_a0"].get("resolu")),
            "resolu_ajuste": bool(r["eval_a0"].get("resolu_ajuste")),
        }

    lignes = [ligne(r) for r in recs]
    diffs = {r["instance_id"]: r["a0"].get("diff") for r in recs}
    return {
        "taches": lignes,
        "diffs_resolus": {
            x["instance_id"]: diffs[x["instance_id"]] for x in lignes if x["resolu_ajuste"]
        },
    }


# ---------------------------------------------------------------- rejeu (Podman)


def attendre_ram(etape: str = "") -> None:
    """Entre deux étapes : le rejeu s'arrête tant que le drapeau de la veille RAM est là (sous
    1 Go), et reprend quand elle le retire (au-dessus de 3 Go). Chaque pause est notée."""
    if not PAUSE.exists():
        return
    debut = dt.datetime.now()
    motif = PAUSE.read_text(encoding="utf-8").strip()
    print(f"PAUSE ({etape}) : {motif}", flush=True)
    while PAUSE.exists():
        time.sleep(15)
    ligne = {
        "debut": debut.isoformat("T", "seconds"),
        "duree_s": round((dt.datetime.now() - debut).total_seconds()),
        "etape": etape,
        "motif": motif,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "pauses.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    print(f"REPRISE après {ligne['duree_s']} s", flush=True)


def pytest_statuts(sbx, fichiers: list[str]) -> dict:
    """Même commande que la validation de l'agent, avec « -rA » pour lire chaque statut."""
    from eval.swe_harness import parse_log_pytest

    res = sbx.run(["-m", "pytest", "-q", "-rA", *fichiers])
    statuts = parse_log_pytest(res.stdout)
    return {
        "ok": res.ok,
        "rc": res.returncode,
        "delai_depasse": res.timed_out,
        "n_passes": sum(v == "PASSED" for v in statuts.values()),
        "echecs": sorted(k for k, v in statuts.items() if v in ("FAILED", "ERROR")),
        "fin": (res.stdout + res.stderr)[-600:],
    }


def rejouer_agent(tc, t: dict) -> dict:
    """Conteneur d'agent : état avant patch, puis chaque candidat comme dans la validation."""
    from autodebug.sandbox import Edit, EditError

    tests = t["tests_regression"]
    with tc.factory(None, timeout_s=TIMEOUT_S) as sbx:
        sbx.write(t["repro_file"], t["repro_code"])
        avant = {
            "repro": pytest_statuts(sbx, [t["repro_file"]]),
            "regression": pytest_statuts(sbx, tests) if tests else None,
        }
    candidats = {}
    for c in t["candidats"]:
        attendre_ram(f"{t['instance_id']} {c['nom']} (agent)")
        with tc.factory(None, timeout_s=TIMEOUT_S) as sbx:
            sbx.write(t["repro_file"], t["repro_code"])
            try:
                sbx.apply([Edit(**e) for e in c["edits"]])
            except (EditError, OSError, ValueError, RuntimeError) as exc:
                candidats[c["nom"]] = {"applique": False, "detail": str(exc)[:300]}
                continue
            candidats[c["nom"]] = {
                "applique": True,
                "repro": pytest_statuts(sbx, [t["repro_file"]]),
                "regression": pytest_statuts(sbx, tests) if tests else None,
            }
    return {"avant": avant, "candidats": candidats}


def noter_oracle(cl, image: str, task: dict, t: dict, nom: str) -> dict:
    """Harnais officiel : patch du candidat + test_patch, règles stricte et ajustée."""
    from eval.e4_night import MEM_LIMIT, remove_container
    from eval.swe_harness import SpecHarness, resolu_ajuste

    from autodebug.sandbox import Edit
    from autodebug.sandbox_podman import PodmanSandbox

    remove_container(cl, nom)
    hsb = PodmanSandbox(image, client=cl, name=nom, network="bridge", mem_limit=MEM_LIMIT)
    try:
        h = SpecHarness(hsb, task)
        attendre_ram(f"{t['instance_id']} (installation du harnais)")
        if h.setup():
            return {"erreur": f"installation du harnais : rc {h.install_rc}"}
        ref = h.evaluate(task["patch"])
        exclus = list(ref.get("p2p_echecs_tous") or [])
        notes, vus = {}, {}
        for c in t["candidats"]:
            cle = json.dumps(c["edits"])
            if cle not in vus:
                attendre_ram(f"{t['instance_id']} {c['nom']} (oracle)")
                r = h.evaluate(agent_edits=[Edit(**e) for e in c["edits"]])
                vus[cle] = {
                    "strict": bool(r.get("resolu")),
                    "ajuste": resolu_ajuste(r, exclus),
                    **{
                        k: r.get(k)
                        for k in (
                            "raison",
                            "f2p_passent",
                            "f2p_total",
                            "p2p_passent",
                            "p2p_total",
                            "timed_out",
                        )
                    },
                }
            notes[c["nom"]] = vus[cle]
        return {
            "reference_f2p_ok": ref.get("f2p_passent") == ref.get("f2p_total"),
            "reference_strict": bool(ref.get("resolu")),
            "n_p2p_exclus": len(exclus),
            "candidats": notes,
        }
    finally:
        hsb.close()


def rejouer_une(cl, t: dict) -> dict:
    from eval.e4_night import MEM_LIMIT, client, has_image, image_of, remove_container, slug
    from eval.swe_harness import load_task

    from autodebug.podman_task import TaskContainer
    from autodebug.sandbox_podman import pull_image

    iid = t["instance_id"]
    task = load_task(iid)
    image = image_of(task)
    cl = cl or client()
    if not has_image(cl, image):
        pull_image(task["docker_image"])
    nom = f"diag-a1-{slug(iid)}"
    remove_container(cl, nom)
    tc = TaskContainer(
        image,
        cl,
        task["install_config"],
        requirements=task.get("requirements"),
        mem_limit=MEM_LIMIT,
        name=nom,
    )
    try:
        attendre_ram(f"{iid} (installation de l'agent)")
        rc = tc.install(extra_pip=("coverage",))
        agent = {"install_rc": rc, **rejouer_agent(tc, t)}
    finally:
        tc.close()
    oracle = noter_oracle(cl, image, task, t, f"diag-h-{slug(iid)}")
    return {"instance_id": iid, "agent": agent, "oracle": oracle}


def rejouer() -> None:
    from eval.e4_night import client, image_of
    from eval.swe_harness import load_task

    taches = lire(OUT / "candidats.json")
    for i, t in enumerate(taches, 1):
        iid = t["instance_id"]
        sortie = REJEU / f"{iid}.json"
        if sortie.exists():
            continue
        attendre_ram(f"{iid} (début)")
        libre = shutil.disk_usage(ROOT.anchor).free / 1e9
        if libre < DISQUE_MIN_GO:
            raise SystemExit(f"GARDE-FOU DISQUE : {libre:.1f} Go < {DISQUE_MIN_GO} Go")
        t0 = time.perf_counter()
        for essai in (1, 2):
            try:
                res = rejouer_une(None, t)
                break
            except Exception as exc:  # infrastructure : un nouvel essai, puis on continue
                res = {"instance_id": iid, "erreur_infra": f"{type(exc).__name__}: {exc}"[:400]}
                print(f"[{i}/{len(taches)}] {iid} : erreur (essai {essai}) {exc}", flush=True)
                time.sleep(30)
        res["duree_s"] = round(time.perf_counter() - t0, 1)
        ecrire(sortie, res)
        try:
            client().images.remove(image_of(load_task(iid)), force=True)
        except Exception as exc:
            print(f"image non supprimée : {exc}", flush=True)
        print(f"[{i}/{len(taches)}] {iid} terminé en {res['duree_s']} s", flush=True)


# ---------------------------------------------------------------- rapport


def raison_rejet(c: dict, avant: dict) -> str:
    """Raison de rejet d'un candidat, au sens de la validation de l'agent."""
    if not c["applique"]:
        return "SEARCH/REPLACE non applicable"
    repro_ok = c["repro"]["ok"]
    reg = c["regression"]
    if reg is None or reg["ok"]:
        return "accepté" if repro_ok else "test de reproduction en échec"
    base = avant["regression"]
    nouveaux = set(reg["echecs"]) - set(base["echecs"])
    if base["ok"]:
        suite = "régression : nouveaux échecs"
    elif nouveaux:
        suite = "régression : échecs anciens et nouveaux"
    elif reg["echecs"]:
        suite = "régression : seulement des tests déjà en échec"
    else:
        suite = "régression : échec avant et après, sans statut par test"
    return suite if repro_ok else f"test de reproduction en échec ; {suite}"


def rapport() -> None:
    recs = [r for r in records() if not r.get("env_invalide")]
    taches = lire(OUT / "candidats.json")
    rejeu = {p.stem: lire(p) for p in REJEU.glob("*.json")}
    reproduites = [r for r in recs if r["a1"].get("reproduit")]
    top5 = [r for r in reproduites if r["localisation"].get("a1_acc5_fonction")]
    lignes = []
    for t in taches:
        j = rejeu.get(t["instance_id"])
        if not j or "agent" not in j:
            continue
        enreg = {v["patch"]: v for v in t["validations_enregistrees"]}
        for c in t["candidats"]:
            a = j["agent"]["candidats"][c["nom"]]
            o = (j["oracle"].get("candidats") or {}).get(c["nom"], {})
            e = enreg.get(c["nom"])
            conforme = None
            if e:
                conforme = (
                    bool(a["applique"] and a["repro"]["ok"]) == e["passes_repro"]
                    and bool(a["applique"] and (a["regression"] is None or a["regression"]["ok"]))
                    == e["passes_regression"]
                )
            lignes.append(
                {
                    "instance_id": t["instance_id"],
                    "candidat": c["nom"],
                    "applique": a["applique"],
                    "repro_ok": bool(a["applique"] and a["repro"]["ok"]),
                    "raison": raison_rejet(a, j["agent"]["avant"]),
                    "oracle_strict": o.get("strict"),
                    "oracle_ajuste": o.get("ajuste"),
                    "conforme_au_final": conforme,
                    "top5_fonction": any(r["instance_id"] == t["instance_id"] for r in top5),
                }
            )

    def taches_avec(cond) -> int:
        return len({x["instance_id"] for x in lignes if cond(x)})

    def ok_reg(x: dict) -> bool:
        return x["raison"] == "accepté"

    entonnoir = {
        "taches_env_valide": len(recs),
        "reproduction_valide": len(reproduites),
        "bonne_fonction_top5 (parmi les reproduites)": len(top5),
        "explication_produite": sum(bool(r["a1"].get("cause")) for r in reproduites),
        "patchs_generes": len(taches),
        "taches_rejouees": len({x["instance_id"] for x in lignes}),
        "au_moins_un_patch_applique": taches_avec(lambda x: x["applique"]),
        "au_moins_un_patch_passe_la_reproduction": taches_avec(lambda x: x["repro_ok"]),
        "au_moins_un_patch_sans_echec_de_regression": taches_avec(ok_reg),
        "selectionne": sum(bool(r["a1"].get("patch_selectionne")) for r in recs),
    }
    ecrire(OUT / "entonnoir.json", {"entonnoir": entonnoir, "candidats": lignes})
    print(json.dumps(entonnoir, ensure_ascii=False, indent=1))
    print("candidats :", len(lignes))
    print(collections.Counter(x["raison"] for x in lignes))
    for cle in ("oracle_strict", "oracle_ajuste"):
        bons = [x for x in lignes if x[cle]]
        print(cle, len(bons), "candidats ;", len({x["instance_id"] for x in bons}), "tâches")
    print("conformes au final :", collections.Counter(x["conforme_au_final"] for x in lignes))


if __name__ == "__main__":
    commandes = {"extraire": extraire, "rejouer": rejouer, "rapport": rapport}
    commandes[sys.argv[1]]()
