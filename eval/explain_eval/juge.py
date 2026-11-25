"""Juge LLM (gpt-oss-20b) des paires d'explications A/B.

Lit ``paires.jsonl`` de ``build_kit.py`` et **jamais** ``mapping.json``. Prompt unique et figé
(``juge_prompt.md``, empreinte écrite dans docs/analyse_prevue.md § 6 avant la première note),
température 0, graine 42, mêmes coupes pour toutes les paires. Le patch de référence est donné au
juge (écart au protocole, même section).

Sorties : ``notes_juge.jsonl`` et ``notes_juge.csv`` (format de ``annoter.html``, annotateur
``juge_llm``, lisible par ``score.py``).

Usage : python eval/explain_eval/juge.py --paires <dossier>/paires.jsonl --sortie <dossier>
        (llama-server avec gpt-oss-20b sur 127.0.0.1:8080 ; reprise sur les paires déjà notées)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROMPT = HERE / "juge_prompt.md"
PROMPT_SHA256 = "4fb7a072166b6711430da89a32327285a705bdc3512f3a3519e49136030de958"
URL = "http://127.0.0.1:8080"
ISSUE_MAX, PATCH_MAX = 6000, 12000
MAX_TOKENS = 6000
ESSAIS = 2
CRITERES = ("cause", "emplacement", "preuves", "clarte")
CLES = [f"{c}_{k}" for c in ("A", "B") for k in CRITERES]


def prompt_fige(path: Path = PROMPT) -> str:
    """Texte du prompt, refusé si son empreinte (fins de ligne LF) a changé."""
    texte = path.read_bytes().replace(b"\r\n", b"\n")
    empreinte = hashlib.sha256(texte).hexdigest()
    if empreinte != PROMPT_SHA256:
        raise SystemExit(f"prompt du juge modifié ({empreinte}) : il est figé, ARRÊT")
    return texte.decode("utf-8")


def construire(modele: str, paire: dict[str, Any]) -> str:
    """Remplit le prompt en une passe : une accolade dans les données ne remplace rien."""
    valeurs = {
        "issue": str(paire["issue"])[:ISSUE_MAX],
        "candidats": "\n".join(str(c) for c in paire["candidats"]),
        "patch": str(paire["patch"])[:PATCH_MAX],
        "A": str(paire["A"]),
        "B": str(paire["B"]),
    }
    reste, morceaux = modele, []
    for cle in ("issue", "candidats", "patch", "A", "B"):
        avant, _, reste = reste.partition("{" + cle + "}")
        morceaux += [avant, valeurs[cle]]
    return "".join(morceaux) + reste


def lire_reponse(contenu: str) -> dict[str, Any]:
    """Dernier objet JSON de la réponse contenant des notes valides (1 à 5) et une préférence."""
    decodeur = json.JSONDecoder()
    trouve: dict[str, Any] | None = None
    for i, car in enumerate(contenu):
        if car != "{":
            continue
        try:
            obj, _ = decodeur.raw_decode(contenu[i:])
        except ValueError:
            continue
        if isinstance(obj, dict) and "notes" in obj:
            trouve = obj
    if trouve is None:
        raise ValueError("aucun objet JSON avec des notes")
    notes = trouve["notes"]
    for cle in CLES:
        valeur = notes.get(cle) if isinstance(notes, dict) else None
        if type(valeur) is not int or not 1 <= valeur <= 5:
            raise ValueError(f"note {cle} invalide : {valeur!r}")
    if trouve.get("preference") not in ("A", "B", "egalite"):
        raise ValueError(f"préférence invalide : {trouve.get('preference')!r}")
    return {
        "notes": {c: notes[c] for c in CLES},
        "preference": trouve["preference"],
        "commentaire": str(trouve.get("commentaire") or "")[:500],
    }


def appeler(prompt: str) -> str:
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "seed": 42,
        "max_tokens": MAX_TOKENS,
    }
    req = urllib.request.Request(
        f"{URL}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=1800) as resp:
        return json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"] or ""


def modele_servi() -> str:
    with urllib.request.urlopen(f"{URL}/props", timeout=10) as resp:
        return str(json.loads(resp.read().decode("utf-8")).get("model_path") or "")


def ecrire_csv(notes: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["instance_id", "annotateur", "preference", *CLES, "commentaire"])
        for n in notes:
            w.writerow(
                [n["instance_id"], "juge_llm", n["preference"]]
                + [n["notes"][c] for c in CLES]
                + [n["commentaire"]]
            )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--paires", type=Path, required=True)
    ap.add_argument("--sortie", type=Path, required=True)
    a = ap.parse_args(argv)
    modele = prompt_fige()
    servi = modele_servi()
    if "gpt-oss" not in servi.lower():
        raise SystemExit(f"le serveur ne sert pas gpt-oss ({servi}) : ARRÊT")
    paires = [json.loads(x) for x in a.paires.read_text(encoding="utf-8").splitlines() if x]
    a.sortie.mkdir(parents=True, exist_ok=True)
    journal = a.sortie / "notes_juge.jsonl"
    notes = (
        [json.loads(x) for x in journal.read_text(encoding="utf-8").splitlines() if x]
        if journal.exists()
        else []
    )
    faites = {n["instance_id"] for n in notes}
    for i, paire in enumerate(paires, start=1):
        iid = paire["instance_id"]
        if iid in faites:
            continue
        prompt, t0, resultat, erreur = construire(modele, paire), time.perf_counter(), None, ""
        for _ in range(ESSAIS):
            try:
                resultat = lire_reponse(appeler(prompt))
                break
            except (OSError, ValueError, KeyError) as exc:
                erreur = f"{type(exc).__name__}: {str(exc)[:150]}"
        duree = round(time.perf_counter() - t0, 1)
        if resultat is None:
            print(f"[{i}/{len(paires)}] {iid} : non noté ({erreur})", flush=True)
            continue
        ligne = {"instance_id": iid, **resultat, "duree_s": duree}
        notes.append(ligne)
        with journal.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        print(f"[{i}/{len(paires)}] {iid} : noté en {duree} s", flush=True)
    ecrire_csv(notes, a.sortie / "notes_juge.csv")
    print(f"paires notées : {len(notes)}/{len(paires)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
