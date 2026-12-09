"""E4 : rapport A0 contre A1 à partir des checkpoints eval/results/tuning_a0_a1/<tâche>.json.

Sorties : eval/results/tuning_a0_a1.json et eval/results/tuning_a0_a1.md.

- Résolu A0 et A1 : règle stricte (demandée) et règle ajustée, IC 95 % de Wilson, McNemar exact.
- Les évaluations d'A0 faussées par le défaut ``strip()`` (patch rc 128, non réévaluées par
  eval/e4_reeval_a0.py) comptent comme « non mesuré », jamais comme un échec.
- A1 : reproduction, Acc@5 fichier et fonction contre BM25, première cause d'échec par tâche.
- A0 : mode d'échec principal par tâche.
- Durées par tâche et par agent, temps de pull ; environnements invalides ; correctifs du harnais
  et tâches à refaire.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SET_FILE = ROOT / "eval" / "sets" / "tuning.txt"
CK = ROOT / "eval" / "results" / "tuning_a0_a1"
WORK = ROOT / "data" / "e4"
OUT_JSON = ROOT / "eval" / "results" / "tuning_a0_a1.json"
OUT_MD = ROOT / "eval" / "results" / "tuning_a0_a1.md"
MENTION = (
    "CHIFFRES PARTIELS, ensemble de développement (tuning.txt) : à ne pas citer comme évaluation."
)

# Correctifs du harnais faits pendant la nuit du 22/11/2026 et tâches qu'ils obligent à refaire.
CORRECTIFS = [
    ("`packages: environment.yml` passé à pip (échec d'installation)", "aucune (avant E4)"),
    ("`requirements.txt` sans `reqs_path` non écrit", "aucune (avant E4)"),
    ("Dossier de `reqs_path` absent (`requirements/base.txt`)", "google-auth-424 (refaite)"),
    ("Entrées groupées de `pip_packages` (« pytest pytest-xdist »)", "borg-6683 (à refaire)"),
    (
        "Tâches SWE-bench-Live : lecture, suite complète, réseau pour le harnais seul",
        "les 7 tâches Live (faites ou à refaire)",
    ),
    (
        "Règle ajustée (P2P en échec avec la référence exclus), en plus de la stricte",
        "lstmcpipe-399, conan-16870 (refaites)",
    ),
    (
        "Copie hôte d'A1 : caches et noms invalides sous Windows (`.pytest_cache`)",
        "urllib3-3527 (à refaire)",
    ),
    (
        "Repli sur la commande de test suivante tant qu'aucun test ne passe",
        "conan-18676 (à refaire)",
    ),
    (
        "**Diff d'A0 passé par `strip()` : `git apply` rc 128 (« corrupt patch »)**",
        "**toutes les évaluations d'A0** : `eval.e4_reeval_a0` (sans relancer l'agent)",
    ),
]
A_REFAIRE = {
    "conan-io__conan-17387": "interrompue par l'arrêt (A0 et A1 faits, harnais non passé)",
    "urllib3__urllib3-3527": "A1 a planté (copie hôte, `.pytest_cache`) ; résultat archivé",
    "conan-io__conan-18676": "commande de test sans repli : 0/4613 avec la référence ; archivé",
}
INVALIDE_POURQUOI = {
    "scottwernervt__favicon-17": "la spécification épingle pytest==7.0.1, ce qui casse "
    "pytest-asyncio de l'image : la suite ne se charge pas",
}
TEST_RE = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def mcnemar_exact(b: int, c: int) -> float:
    """p bilatéral exact (binomial, p = 0,5) sur les paires discordantes b et c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def rate(k: int, n: int) -> str:
    if n == 0:
        return "non mesuré (0 tâche)"
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.0f} % [Wilson 95 % : {100 * lo:.0f} ; {100 * hi:.0f} %]"


def a0_mesure(r: dict) -> bool:
    """L'évaluation d'A0 est-elle fiable ? (pas le défaut strip() non réévalué)"""
    ev = r.get("eval_a0") or {}
    if r.get("eval_a0_reevalue"):
        return True
    if ev.get("raison") == "aucun diff":
        return True  # aucun patch : non résolu, sans dépendre de git apply
    return "patch_agent_rc" in ev and ev.get("patch_agent_rc") != 128


def cause_a1(r: dict) -> str:
    """Première cause d'échec d'A1 : environnement invalide, timeout, non reproduit, test faux,
    localisation ratée, patch faux, erreur d'infrastructure."""
    if r.get("env_invalide"):
        return "environnement invalide"
    a1 = r.get("a1") or {}
    ev = r.get("eval_a1") or {}
    if ev.get("resolu"):
        return "résolu"
    if ev.get("resolu_ajuste"):
        return "résolu (règle ajustée seulement)"
    if a1.get("install_rc") is None and a1.get("rc_processus") not in (0, None):
        return "erreur d'infrastructure"
    if a1.get("arrete"):
        return "timeout (20 min)"
    if not a1.get("reproduit"):
        essais = a1.get("essais_repro") or []
        faux = [
            e
            for e in essais
            if e.get("rejet") == "juge" or "le test passe" in (e.get("raison") or "")
        ]
        if faux:
            return "test faux (s'exécute, mais passe sur le code bogué ou hors sujet selon le juge)"
        return "non reproduit (test inexécutable : import, nom, syntaxe, exception du test)"
    loc = r.get("localisation") or {}
    if not loc.get("a1_acc5_fichier"):
        return "localisation ratée (fichier de référence hors top-5)"
    if not a1.get("patch_selectionne"):
        return "patch faux (aucun candidat ne passe reproduction + régression)"
    return "patch faux (retenu, mais tests cachés en échec)"


def a0_mode(r: dict) -> str:
    """Mode d'échec principal d'A0 (sans l'évaluation, faussée tant qu'elle n'est pas refaite)."""
    if r.get("env_invalide"):
        return "—"
    a0 = r.get("a0") or {}
    diff = a0.get("diff") or ""
    timeout = a0.get("exit_status") == "TimeExceeded" or bool(a0.get("arrete"))
    files = re.findall(r"^diff --git a/(\S+) b/", diff, re.M)
    src = [f for f in files if f.endswith(".py") and "/" in f and not TEST_RE.search(f)]
    if not diff.strip():
        quoi = "pas de patch"
    elif not src:
        quoi = "pas de correctif (fichiers annexes seulement : scripts, requirements)"
    else:
        quoi = f"patch candidat ({', '.join(src[:2])})"
    return quoi + (" ; timeout (budget de 20 min épuisé)" if timeout else "")


NOTE_INSTALLATION = (
    "Installation du harnais : dev_easy a tourné avec l'ancienne procédure (dépendances "
    "réinstallées), le final et l'ablation avec la nouvelle (seule « install », comme SWE-bench) : "
    "les taux d'environnements valides ne sont pas directement comparables."
)


def configure(ensemble: str, f3: str = "toutes", loc: str = "complete") -> None:
    """Ensemble du rapport : « tuning » (défaut) ou « dev_easy » (F4, ensemble de développement)."""
    global SET_FILE, CK, OUT_JSON, OUT_MD, MENTION, CORRECTIFS, A_REFAIRE, TITRE
    if ensemble == "dev_easy":
        SET_FILE = ROOT / "eval" / "sets" / "dev_easy.txt"
        tag = f3.replace(",", "+")
        CK = ROOT / "eval" / "results" / f"dev_easy_f3_{tag}"
        OUT_JSON = ROOT / "eval" / "results" / f"dev_easy_f3_{tag}.json"
        OUT_MD = ROOT / "eval" / "results" / f"dev_easy_f3_{tag}.md"
        MENTION = (
            "ENSEMBLE DE DÉVELOPPEMENT (dev_easy.txt, 40 tâches faciles de SWE-rebench) : "
            "chiffres de réglage, à ne pas citer comme évaluation."
        )
        CORRECTIFS, A_REFAIRE = [], {}
        TITRE = f"# F4 — A1 (F3 = {f3}, Qwen3.5-9B) sur dev_easy.txt ; A0 si lancé"
    elif ensemble == "final":
        SET_FILE = ROOT / "eval" / "sets" / "final.txt"
        CK = ROOT / "eval" / "results" / "final"
        OUT_JSON = ROOT / "eval" / "results" / "final.json"
        OUT_MD = ROOT / "eval" / "results" / "final.md"
        MENTION = (
            "ÉVALUATION FINALE (final.txt, 80 tâches) : agent gelé (tag gel-agent), "
            f"configuration F3 = {f3}."
        )
        CORRECTIFS, A_REFAIRE = [], {}
        TITRE = "# Évaluation finale — A0 (mini-swe-agent) contre A1 gelé, final.txt, Qwen3.5-9B"
    elif ensemble == "ablation":
        SET_FILE = ROOT / "eval" / "sets" / "ablation.txt"
        CK = ROOT / "eval" / "results" / f"ablation30_loc_{loc}"
        OUT_JSON = ROOT / "eval" / "results" / f"ablation30_loc_{loc}.json"
        OUT_MD = ROOT / "eval" / "results" / f"ablation30_loc_{loc}.md"
        MENTION = (
            "ABLATION RÉDUITE (30 premières tâches de ablation.txt) : A1 gelé, "
            f"localisation = {loc} ; ne sert pas à publier un chiffre absolu."
        )
        CORRECTIFS, A_REFAIRE = [], {}
        TITRE = f"# Ablation réduite — A1 gelé, localisation {loc}, 30 tâches de ablation.txt"


TITRE = "# E4 — A0 (mini-swe-agent) contre A1 (autodebug), tuning.txt, Qwen3.5-9B"


def main(ensemble: str = "tuning", f3: str = "toutes", loc: str = "complete") -> int:
    configure(ensemble, f3, loc)
    ids = [x for x in SET_FILE.read_text(encoding="utf-8").split() if x]
    if ensemble == "ablation":
        ids = ids[:30]  # ablation réduite : 30 premières tâches, ordre du fichier
    recs = {}
    for i in ids:
        f = CK / f"{i}.json"
        if f.exists():
            recs[i] = json.loads(f.read_text(encoding="utf-8"))
    valid = [r for r in recs.values() if not r.get("env_invalide")]
    invalid = [r for r in recs.values() if r.get("env_invalide")]

    def strict_ok(r: dict) -> bool:
        return bool(r.get("env_strict_valide", not r.get("env_invalide")))

    def res(r: dict, kind: str, ajuste: bool) -> bool:
        ev = r.get(f"eval_{kind}", {})
        return bool(ev.get("resolu_ajuste", ev.get("resolu")) if ajuste else ev.get("resolu"))

    def bloc(rs: list[dict], ajuste: bool) -> dict:
        a1 = [res(r, "a1", ajuste) for r in rs]
        mes = [r for r in rs if a0_mesure(r)]
        paires = [(res(r, "a0", ajuste), res(r, "a1", ajuste)) for r in mes]
        b_ = sum(u and not v for u, v in paires)
        c_ = sum(v and not u for u, v in paires)
        return {
            "n": len(rs),
            "resolu_a1": rate(sum(a1), len(rs)),
            "resolu_a0": rate(sum(u for u, _ in paires), len(mes)),
            "a0_non_mesure": len(rs) - len(mes),
            "mcnemar": {
                "paires": len(mes),
                "a0_seul": b_,
                "a1_seul": c_,
                "p_exact": round(mcnemar_exact(b_, c_), 4),
            },
        }

    strict_set = [r for r in valid if strict_ok(r)]
    rs = bloc(strict_set, ajuste=False)
    ra = bloc(valid, ajuste=True)
    repro = sum(bool(r.get("a1", {}).get("reproduit")) for r in valid)
    locm = [r.get("localisation") or {} for r in valid]
    locm = [x for x in locm if "a1_acc5_fichier" in x]

    def cnt(key: str) -> int:
        return sum(bool(x.get(key)) for x in locm)

    def med(v: list[float]) -> str:
        return f"{statistics.median(v):.0f} s (n = {len(v)})" if v else "non mesuré"

    causes: dict[str, int] = {}
    modes: dict[str, int] = {}
    for r in valid:
        k = cause_a1(r).split(" (")[0]
        causes[k] = causes.get(k, 0) + 1
        m = a0_mode(r).split(" (")[0].split(" ;")[0]
        modes[m] = modes.get(m, 0) + 1
    n_timeout_a0 = sum("timeout" in a0_mode(r) for r in valid)

    # Les marqueurs restent dans WORK d'un ensemble à l'autre : ne garder que ceux de celui-ci.
    interrompues = sorted(
        i
        for i in (p.name.split(".")[0] for p in WORK.glob("*.interrompu.json"))
        if i in ids and i not in recs
    )
    non_faites = [i for i in ids if i not in recs]
    a_refaire = {i: A_REFAIRE[i] for i in non_faites if i in A_REFAIRE and i not in interrompues}
    non_lancees = [i for i in non_faites if i not in A_REFAIRE and i not in interrompues]
    summary = {
        "mention": MENTION,
        "taches_ensemble": len(ids),
        "taches_terminees": len(recs),
        "env_valides": len(valid),
        "env_valides_strict": len(strict_set),
        "env_invalides": {
            r["instance_id"]: INVALIDE_POURQUOI.get(r["instance_id"])
            or (
                f"erreur d'infrastructure : {r['erreur_infra'][:160]}"
                if r.get("erreur_infra")
                else ""
            )
            for r in invalid
        },
        "interrompues": interrompues,
        "a_refaire": a_refaire,
        "non_lancees": non_lancees,
        "regle_stricte": rs,
        "regle_ajustee": ra,
        "reproduction_a1": rate(repro, len(valid)),
        "acc5_fichier_a1": rate(cnt("a1_acc5_fichier"), len(locm)),
        "acc5_fichier_bm25": rate(cnt("bm25_acc5_fichier"), len(locm)),
        "acc5_fonction_a1": rate(cnt("a1_acc5_fonction"), len(locm)),
        "acc5_fonction_bm25": rate(cnt("bm25_acc5_fonction"), len(locm)),
        "causes_a1": causes,
        "modes_a0": modes,
        "a0_timeouts": f"{n_timeout_a0}/{len(valid)}",
        "duree_mediane_a0": med([r["a0"]["duree_totale_s"] for r in valid if r.get("a0")]),
        "duree_mediane_a1": med([r["a1"]["duree_totale_s"] for r in valid if r.get("a1")]),
        "duree_mediane_tache": med([r["duree_tache_s"] for r in valid if r.get("duree_tache_s")]),
        "correctifs_harnais": [{"correctif": c, "a_refaire": t} for c, t in CORRECTIFS],
    }
    rows = []
    for i in ids:
        r = recs.get(i)
        if r is None:
            if i in interrompues:
                etat = "interrompue, à refaire"
            elif i in A_REFAIRE:
                etat = "à refaire (correctif du harnais)"
            else:
                etat = "non lancée"
            rows.append({"tache": i, "etat": etat})
            continue
        a0, a1 = r.get("a0") or {}, r.get("a1") or {}
        if r.get("env_invalide"):
            env = "invalide"
        elif strict_ok(r):
            env = "strict"
        else:
            env = f"ajusté ({(r.get('controle') or {}).get('n_p2p_exclus')} P2P exclus)"
        inval = r.get("env_invalide")
        rows.append(
            {
                "tache": i,
                "env": env,
                "a0_resolu": None
                if inval
                else (res(r, "a0", False) if a0_mesure(r) else "non mesuré"),
                "a1_resolu": None if inval else res(r, "a1", False),
                "a1_resolu_ajuste": None if inval else res(r, "a1", True),
                "a1_reproduit": a1.get("reproduit"),
                "loc": r.get("localisation"),
                "pull_s": r.get("pull_s"),
                "harnais_install_s": r.get("harnais_install_s"),
                "a0_s": a0.get("duree_totale_s"),
                "a0_appels_modele": a0.get("n_appels_modele"),
                "a1_s": a1.get("duree_totale_s"),
                "a1_etapes_s": a1.get("durees_etapes"),
                "tache_s": r.get("duree_tache_s"),
                "cause_a1": cause_a1(r),
                "mode_a0": a0_mode(r),
            }
        )
    OUT_JSON.write_text(
        json.dumps({"resume": summary, "taches": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
        newline="\n",
    )

    def yn(v) -> str:
        if v is None:
            return "—"
        if isinstance(v, str):
            return v
        return "oui" if v else "non"

    def mc(b: dict) -> str:
        m = b["mcnemar"]
        return f"{m['paires']} paires, {m['a0_seul']} / {m['a1_seul']}, p = {m['p_exact']}"

    tuning = CK.name == "tuning_a0_a1"
    NOTE_A0 = [
        "- **A0 : évaluations faussées** par un défaut du harnais (diff passé par `strip()`, "
        "`git apply` rc 128). Comptées « non mesuré » tant que "
        "`python -m uv run python -m eval.e4_reeval_a0` ne les a pas refaites (sans relancer "
        "l'agent : les diffs sont dans les checkpoints).",
    ]
    md = [
        TITRE,
        "",
        f"> **{MENTION}**",
        "",
        *([] if tuning else [NOTE_INSTALLATION, ""]),
        "## Avancement",
        "",
        f"- Terminées : **{len(recs)}/{len(ids)}** (environnement valide : {len(valid)}, dont "
        f"{len(strict_set)} au sens strict ; invalide : {len(invalid)}).",
        f"- Interrompue, à refaire : {', '.join(interrompues) or 'aucune'}.",
        "- À refaire (correctif du harnais) : "
        + (", ".join(f"{i} ({m})" for i, m in a_refaire.items()) or "aucune")
        + ".",
        f"- Non lancées : {', '.join(non_lancees) or 'aucune'}.",
        "",
        "## Résolu",
        "",
        "- **Règle stricte** (demandée) : patch + test_patch, tous les FAIL_TO_PASS et tous les "
        "PASS_TO_PASS passent ; tâches où la référence passe tout.",
        "- **Règle ajustée** : tous les FAIL_TO_PASS, et les PASS_TO_PASS qui passent avec la "
        "référence ici ; tâches où la référence passe tous les FAIL_TO_PASS.",
        *(NOTE_A0 if tuning else []),
        "",
        "| Mesure | Règle stricte | Règle ajustée |",
        "|---|---|---|",
        f"| Tâches | {rs['n']} | {ra['n']} |",
        f"| Résolu A1 | {rs['resolu_a1']} | {ra['resolu_a1']} |",
        f"| Résolu A0 (évaluations fiables) | {rs['resolu_a0']} ; non mesuré : "
        f"{rs['a0_non_mesure']} | {ra['resolu_a0']} ; non mesuré : {ra['a0_non_mesure']} |",
        f"| McNemar exact A0 seul / A1 seul | {mc(rs)} | {mc(ra)} |",
        "",
        "## A1 : reproduction et localisation (tâches à environnement valide)",
        "",
        "| Mesure | A1 | BM25 seul |",
        "|---|---|---|",
        f"| Reproduction | {summary['reproduction_a1']} | — |",
        f"| Acc@5 fichier | {summary['acc5_fichier_a1']} | {summary['acc5_fichier_bm25']} |",
        f"| Acc@5 fonction | {summary['acc5_fonction_a1']} | {summary['acc5_fonction_bm25']} |",
        "",
        (
            "Une tâche non reproduite n'a pas de candidats A1 : elle compte comme un "
            "échec de localisation pour A1, pas pour BM25 (même index, même issue)."
            if tuning
            else "Une tâche non reproduite a des candidats seulement avec la correction "
            "« secours » (liste tirée de l'issue, sans exécuter de test)."
        ),
        "",
        "## Causes d'échec",
        "",
        "A1 (première cause) : "
        + "; ".join(f"{k} : {v}" for k, v in sorted(causes.items(), key=lambda x: -x[1]))
        + ".",
        "",
        "A0 (mode principal, hors évaluation) : "
        + "; ".join(f"{k} : {v}" for k, v in sorted(modes.items(), key=lambda x: -x[1]))
        + f". Budget de 20 min épuisé : {summary['a0_timeouts']}. Boucles : non mesuré "
        "(trajectoires de mini-swe-agent non sauvegardées).",
        "",
        "## Par tâche",
        "",
        "| Tâche | Env. | A0 résolu | A1 résolu (ajusté) | Repro A1 | Acc@5 fichier A1 / BM25 "
        "| Première cause A1 | Mode A0 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row.get("etat"):
            md.append(f"| {row['tache']} | {row['etat']} | | | | | | |")
            continue
        loc = row["loc"] or {}
        md.append(
            f"| {row['tache']} | {row['env']} | {yn(row['a0_resolu'])} | "
            f"{yn(row['a1_resolu'])} ({yn(row['a1_resolu_ajuste'])}) | {yn(row['a1_reproduit'])} "
            f"| {yn(loc.get('a1_acc5_fichier'))} / {yn(loc.get('bm25_acc5_fichier'))} "
            f"| {row['cause_a1']} | {row['mode_a0']} |"
        )
    md += [
        "",
        "## Durées (secondes)",
        "",
        f"Médianes (environnement valide) : A0 {summary['duree_mediane_a0']} ; A1 "
        f"{summary['duree_mediane_a1']} ; tâche entière {summary['duree_mediane_tache']}. "
        "A0 = installation + agent ; A1 = copie hôte + installation + agent ; tâche = pull "
        "(si non préchargé) + harnais + A0 + A1 + évaluations. Pull 0 = image déjà présente ou "
        "préchargée pendant la tâche précédente.",
        "",
        "| Tâche | Pull | Install. harnais | A0 | Appels LLM A0 | A1 | dont reproduce | Tâche |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row.get("etat"):
            continue
        et = row.get("a1_etapes_s") or {}
        pull = row["pull_s"] if row["pull_s"] is not None else "—"
        md.append(
            f"| {row['tache']} | {pull} | {row['harnais_install_s'] or '—'} | "
            f"{row['a0_s'] or '—'} | {row['a0_appels_modele'] or 'non mesuré'} | "
            f"{row['a1_s'] or '—'} | {et.get('reproduce', '—')} | {row['tache_s'] or '—'} |"
        )
    md += ["", "## Environnements invalides", ""]
    for i, why in summary["env_invalides"].items():
        md.append(f"- **{i}** : {why or 'voir le checkpoint (controle)'}.")
    md += []
    notes_nuit = [
        "",
        "Diagnostics de la nuit (docs/e1_harnais.md) : lstmcpipe-399 et pypsa-964 dépendent de "
        "ressources externes disparues (nom de domaine qui ne se résout plus ; URL en 404) ; "
        "urllib3-3527 et conan-16870 perdent 5 et 1 P2P avec la référence. Ces tâches ne sont "
        "valides que sous la règle ajustée.",
        "",
        "## Correctifs du harnais faits cette nuit",
        "",
        "| Correctif | Tâches à refaire |",
        "|---|---|",
    ]
    if tuning:
        md += notes_nuit
        md += [f"| {c} | {t} |" for c, t in CORRECTIFS]
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(
        main(
            sys.argv[1] if len(sys.argv) > 1 else "tuning",
            sys.argv[2] if len(sys.argv) > 2 else "toutes",
        )
    )
