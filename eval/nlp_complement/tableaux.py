"""Complément NLP (EXPLORATOIRE) : tableaux Markdown tirés de ``resultats.json``.

python -m eval.nlp_complement.tableaux > eval/results/nlp_complement/tableaux.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RES = Path(__file__).resolve().parents[2] / "eval" / "results" / "nlp_complement" / "resultats.json"
NOMS = {
    "reference_v4": "BM25 v4 (référence)",
    "a_mots_vides": "(a) + mots vides retirés",
    "b_porter": "(b) + stemming Porter",
    "c_lemmes": "(c) + lemmatisation WordNet",
    "d_vides_lemmes_porter": "(d) mots vides + lemmes + Porter",
    "word2vec_skipgram": "Word2Vec skip-gram (code)",
    "fasttext": "FastText (code)",
    "glove_6b_100d": "GloVe 6B 100d (pré-entraîné)",
}


def cellule(m: dict) -> str:
    v, (a, b) = m["valeur"], m["ic95"]
    return f"{v:.3f} [{a:.3f} ; {b:.3f}]".replace(".", ",")


def main() -> int:
    d = json.loads(RES.read_text(encoding="utf-8"))
    for niveau in ("fichier", "fonction"):
        n = next(iter(d["resultats"].values()))[niveau]["n"]
        print(f"\n**Niveau {niveau}** ({n} tâches)\n")
        print("| Méthode | Acc@1 | Acc@5 | MRR | McNemar Acc@5 (réf. seule / var. seule, p) |")
        print("|---|---|---|---|---|")
        for k, r in d["resultats"].items():
            x = r[niveau]
            mc = x["mcnemar_acc5_vs_reference"]
            mc_txt = (
                "—"
                if k == "reference_v4"
                else (
                    f"{mc['ref_seule']} / {mc['variante_seule']}, p = {mc['p']:.3f}".replace(
                        ".", ","
                    )
                )
            )
            nom = NOMS.get(k, "RRF BM25 + " + NOMS.get(k.removeprefix("rrf_bm25_"), k))
            print(
                f"| {nom} | {cellule(x['acc1'])} | {cellule(x['acc5'])} | "
                f"{cellule(x['mrr'])} | {mc_txt} |"
            )
    print("\n**Tokens avant / après**\n")
    print(
        "| Entrée | "
        + " | ".join(NOMS[v] for v in next(iter(d["exemples_tokens"].values())))
        + " |"
    )
    print("|---" * (1 + len(next(iter(d["exemples_tokens"].values())))) + "|")
    for ex, var in d["exemples_tokens"].items():
        print(f"| `{ex}` | " + " | ".join("`" + " ".join(t) + "`" for t in var.values()) + " |")
    print("\n**Cinq plus proches voisins**\n")
    print("| Mot | Word2Vec (code) | FastText (code) | GloVe |")
    print("|---|---|---|---|")
    for mot, v in d["voisins"].items():
        cel = [
            ", ".join(v[m]) if v[m] else "hors vocabulaire"
            for m in ("word2vec", "fasttext", "glove")
        ]
        print(f"| {mot} | " + " | ".join(cel) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
