"""Complément NLP (EXPLORATOIRE) : pré-traitement et embeddings de mots pour la localisation.

Lit les extraits de ``extraire.py`` (``data/nlp_complement/symboles/*.json.gz``) et compare, sur
loc200 (vérité connue : fichiers et lignes modifiés par le patch de référence) :

1. BM25 v4 (référence : même découpage des identifiants, même construction des documents, même
   bibliothèque ``bm25s``) et quatre variantes de pré-traitement appliquées à l'issue ET aux
   symboles : (a) mots vides anglais retirés ; (b) stemming Porter ; (c) lemmatisation WordNet ;
   (d) mots vides + lemmatisation + stemming.
2. Recherche dense par moyenne de vecteurs de mots pondérée TF-IDF (cosinus) : Word2Vec
   skip-gram et FastText entraînés ici sur le code des dépôts (identifiants découpés, docstrings,
   commentaires ; ni patch ni tests), GloVe 6B 100d pré-entraîné ; puis fusion RRF BM25 + meilleur
   embedding.

Métriques : Acc@1, Acc@5, MRR au niveau fichier et fonction, IC 95 % bootstrap (10 000, graine 42),
McNemar exact bilatéral sur Acc@5 contre la référence. Environnement séparé
``data/nlp_complement/venv`` (nltk, gensim, bm25s 0.3.16) :

    data/nlp_complement/venv/Scripts/python -m eval.nlp_complement.experience
"""

from __future__ import annotations

import gzip
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter
from functools import cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "nlp_complement"
EXTRAITS = DATA / "symboles"
SORTIE = ROOT / "eval" / "results" / "nlp_complement"
os.environ.setdefault("NLTK_DATA", str(DATA / "nltk_data"))
os.environ.setdefault("GENSIM_DATA_DIR", str(DATA / "gensim-data"))

import bm25s  # noqa: E402
import numpy as np  # noqa: E402
from nltk.corpus import stopwords  # noqa: E402
from nltk.stem import PorterStemmer, WordNetLemmatizer  # noqa: E402

GRAINE = 42
N_BOOT = 10_000
DIM = 100
EPOQUES = 5
RRF_K = 60
MOTS_SONDES = ("parse", "timeout", "encode", "request", "thread")

# ---------------------------------------------------------------- découpage (copie de l'agent)
# Copie conforme de ``autodebug.indexer.tokens.split_identifiers`` (agent gelé, non importé ici
# pour garder l'environnement séparé) ; l'égalité des rangs v4 recalculés le vérifie.
_WORD = re.compile(r"[A-Za-z0-9_]+")
_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def split_identifiers(text: str, min_len: int = 2) -> list[str]:
    tokens: list[str] = []
    for word in _WORD.findall(text or ""):
        tokens.append(word.lower())
        for piece in word.split("_"):
            if not piece:
                continue
            tokens.append(piece.lower())
            tokens.extend(part.lower() for part in _CAMEL.findall(piece))
    seen: set[str] = set()
    out: list[str] = []
    for tok in tokens:
        if len(tok) >= min_len and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def sequence_mots(text: str) -> list[str]:
    """Sous-mots dans l'ordre, avec répétitions (contexte pour Word2Vec / FastText)."""
    out: list[str] = []
    for word in _WORD.findall(text or ""):
        for piece in word.split("_"):
            out.extend(p.lower() for p in _CAMEL.findall(piece) if len(p) >= 2)
    return out


def doc_bm25(sym: dict[str, Any]) -> list[str]:
    """Même document que ``repo_index._bm25_text`` (le nom compte double)."""
    if sym["kind"] == "module":
        nom = split_identifiers(sym["file"].replace("/", " ").replace(".", " "))
    else:
        nom = split_identifiers(sym["id"].split("::", 1)[-1].replace(".", " "))
    reste = " ".join([sym["signature"], sym["docstring"], sym["code"]])
    return nom + nom + split_identifiers(reste)


# ---------------------------------------------------------------- pré-traitements
MOTS_VIDES = frozenset(stopwords.words("english"))
_PORTER = PorterStemmer()
_LEMME = WordNetLemmatizer()


@cache
def _stem(t: str) -> str:
    return _PORTER.stem(t)


@cache
def _lemme(t: str) -> str:
    return _LEMME.lemmatize(_LEMME.lemmatize(t, "n"), "v")


VARIANTES: dict[str, tuple[bool, bool, bool]] = {
    # nom : (mots vides retirés, lemmatisation, stemming)
    "reference_v4": (False, False, False),
    "a_mots_vides": (True, False, False),
    "b_porter": (False, False, True),
    "c_lemmes": (False, True, False),
    "d_vides_lemmes_porter": (True, True, True),
}


def transformer(tokens: list[str], variante: str) -> list[str]:
    vides, lemme, stem = VARIANTES[variante]
    out = []
    for t in tokens:
        if vides and t in MOTS_VIDES:
            continue
        if lemme:
            t = _lemme(t)
        if stem:
            t = _stem(t)
        out.append(t)
    return out


# ---------------------------------------------------------------- vérité et classements
def charger() -> list[dict[str, Any]]:
    taches = []
    for p in sorted(EXTRAITS.glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            taches.append(json.load(fh))
    return taches


def cibles_fonctions(t: dict[str, Any]) -> set[str]:
    """Symbole le plus interne (fonction, méthode, classe) contenant chaque ligne modifiée."""
    par_fichier: dict[str, list[dict[str, Any]]] = {}
    for s in t["symboles"]:
        if s["kind"] != "module":
            par_fichier.setdefault(s["file"], []).append(s)
    out: set[str] = set()
    for f, lignes in t["cibles_lignes"].items():
        syms = par_fichier.get(f, [])
        for ln in lignes:
            dedans = [s for s in syms if s["start_line"] <= ln <= s["end_line"]]
            if dedans:
                out.add(min(dedans, key=lambda s: s["end_line"] - s["start_line"])["id"])
    return out


def rangs(
    ordre: list[int], t: dict[str, Any], fonctions: set[str]
) -> tuple[int | None, int | None]:
    """Meilleur rang du fichier cible et de la fonction cible dans un ordre de symboles."""
    syms = t["symboles"]
    fichiers: dict[str, int] = {}
    r_fonc = None
    for pos, i in enumerate(ordre, start=1):
        s = syms[i]
        if s["file"] not in fichiers:
            fichiers[s["file"]] = len(fichiers) + 1
        if r_fonc is None and s["id"] in fonctions:
            r_fonc = pos
    rf = [fichiers[f] for f in t["cibles_fichiers"] if f in fichiers]
    return (min(rf) if rf else None), r_fonc


def ordre_bm25(docs: list[list[str]], requete: list[str]) -> tuple[list[int], np.ndarray]:
    """Ordre des symboles à score positif (comme ``RepoIndex.search``) et scores complets."""
    n = len(docs)
    scores = np.zeros(n)
    if not requete or not n:
        return [], scores
    bm = bm25s.BM25()
    bm.index(docs, show_progress=False)
    idx, sc = bm.retrieve([requete], k=n, show_progress=False)
    ordre = []
    for i, s in zip(idx[0], sc[0], strict=True):
        scores[int(i)] = float(s)
        if s > 0:
            ordre.append(int(i))
    return ordre, scores


# ---------------------------------------------------------------- statistiques
def metriques(r: list[int | None]) -> dict[str, list[float]]:
    return {
        "acc1": [float(x is not None and x <= 1) for x in r],
        "acc5": [float(x is not None and x <= 5) for x in r],
        "mrr": [1.0 / x if x else 0.0 for x in r],
    }


def ic_bootstrap(v: list[float]) -> list[float]:
    rng = random.Random(GRAINE)
    n = len(v)
    moy = sorted(sum(v[rng.randrange(n)] for _ in range(n)) / n for _ in range(N_BOOT))
    return [round(moy[int(0.025 * N_BOOT)], 4), round(moy[int(0.975 * N_BOOT) - 1], 4)]


def mcnemar(ref: list[float], var: list[float]) -> dict[str, Any]:
    b = sum(1 for x, y in zip(ref, var, strict=True) if x and not y)
    c = sum(1 for x, y in zip(ref, var, strict=True) if y and not x)
    n = b + c
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) * 0.5**n)
    return {"ref_seule": b, "variante_seule": c, "p": round(p, 4)}


# ---------------------------------------------------------------- embeddings
def corpus_entrainement(taches: list[dict[str, Any]]) -> list[list[str]]:
    """Une phrase par symbole distinct (dépôt, identifiant, code) : nom, signature, docstring,
    commentaires et identifiants du code. Ni issue, ni patch, ni tests (exclus de l'extrait)."""
    vus: set[tuple[str, str, int]] = set()
    phrases = []
    for t in taches:
        for s in t["symboles"]:
            cle = (t["repo"], s["id"], hash(s["code"]))
            if cle in vus:
                continue
            vus.add(cle)
            commentaires = " ".join(re.findall(r"#([^\n]*)", s["code"]))
            texte = " ".join(
                [
                    s["id"].split("::", 1)[-1],
                    s["signature"],
                    s["docstring"],
                    commentaires,
                    s["code"],
                ]
            )
            phrase = sequence_mots(texte)[:2000]
            if len(phrase) >= 3:
                phrases.append(phrase)
    return phrases


def frequences_doc(docs: list[list[str]]) -> Counter[str]:
    df: Counter[str] = Counter()
    for d in docs:
        df.update(set(d))
    return df


def vecteurs_ponderes(
    docs: list[list[str]], df: Counter[str], vec: Any, dans_vocab: Any
) -> np.ndarray:
    """Moyenne TF-IDF des vecteurs de mots (IDF calculé sur les symboles de la tâche)."""
    n = len(docs)
    out = np.zeros((n, DIM), dtype=np.float32)
    for i, d in enumerate(docs):
        tf = Counter(d)
        acc = np.zeros(DIM, dtype=np.float32)
        poids = 0.0
        for w, c in tf.items():
            if not dans_vocab(w):
                continue
            p = c * math.log((n + 1) / (df[w] + 1)) + 1e-6
            acc += p * vec(w)
            poids += p
        if poids:
            out[i] = acc / poids
    norme = np.linalg.norm(out, axis=1, keepdims=True)
    norme[norme == 0] = 1.0
    return out / norme


def vecteur_requete(
    tokens: list[str], n: int, df: Counter[str], vec: Any, dans_vocab: Any
) -> np.ndarray:
    acc = np.zeros(DIM, dtype=np.float32)
    poids = 0.0
    for w, c in Counter(tokens).items():
        if not dans_vocab(w):
            continue
        p = c * math.log((n + 1) / (df.get(w, 0) + 1)) + 1e-6
        acc += p * vec(w)
        poids += p
    v = acc / poids if poids else acc
    nv = np.linalg.norm(v)
    return v / nv if nv else v


def main() -> int:
    t0 = time.perf_counter()
    SORTIE.mkdir(parents=True, exist_ok=True)
    taches = charger()
    print(f"{len(taches)} tâches chargées", flush=True)
    controle = sum(t["rang_v4_publie"] == t["rang_v4_recalcule"] for t in taches)
    fonctions = {t["instance_id"]: cibles_fonctions(t) for t in taches}
    docs_base = {t["instance_id"]: [doc_bm25(s) for s in t["symboles"]] for t in taches}
    req_base = {t["instance_id"]: split_identifiers(t["issue"]) for t in taches}

    # ---- 1. pré-traitement
    rangs_par: dict[str, dict[str, tuple[int | None, int | None]]] = {}
    scores_ref: dict[str, np.ndarray] = {}
    for v in VARIANTES:
        rangs_par[v] = {}
        for t in taches:
            iid = t["instance_id"]
            docs = [transformer(d, v) for d in docs_base[iid]]
            ordre, sc = ordre_bm25(docs, transformer(req_base[iid], v))
            rangs_par[v][iid] = rangs(ordre, t, fonctions[iid])
            if v == "reference_v4":
                scores_ref[iid] = sc
        print(f"variante {v} : {time.perf_counter() - t0:.0f} s", flush=True)
    controle_recalcul = sum(
        rangs_par["reference_v4"][t["instance_id"]][0] == t["rang_v4_publie"] for t in taches
    )

    # ---- 2. embeddings
    from gensim.models import FastText, Word2Vec

    phrases = corpus_entrainement(taches)
    n_mots = sum(len(p) for p in phrases)
    print(f"corpus : {len(phrases)} phrases, {n_mots} mots", flush=True)
    commun = {
        "vector_size": DIM,
        "window": 5,
        "min_count": 2,
        "sg": 1,
        "epochs": EPOQUES,
        "workers": max(1, (os.cpu_count() or 2) - 2),
        "seed": GRAINE,
    }
    w2v = Word2Vec(sentences=phrases, **commun)
    print(f"Word2Vec : {len(w2v.wv)} mots, {time.perf_counter() - t0:.0f} s", flush=True)
    ft = FastText(sentences=phrases, min_n=3, max_n=6, **commun)
    print(f"FastText : {len(ft.wv)} mots, {time.perf_counter() - t0:.0f} s", flush=True)
    import gensim.downloader as api

    glove = api.load("glove-wiki-gigaword-100")
    modeles = {
        "word2vec_skipgram": (w2v.wv.__getitem__, w2v.wv.__contains__),
        "fasttext": (ft.wv.__getitem__, lambda w: True),  # sous-mots : jamais hors vocabulaire
        "glove_6b_100d": (glove.__getitem__, glove.__contains__),
    }
    scores_emb: dict[str, dict[str, np.ndarray]] = {m: {} for m in modeles}
    df_par = {i: frequences_doc(d) for i, d in docs_base.items()}
    for m, (vec, dans) in modeles.items():
        rangs_par[m] = {}
        for t in taches:
            iid = t["instance_id"]
            docs = docs_base[iid]
            mat = vecteurs_ponderes(docs, df_par[iid], vec, dans)
            q = vecteur_requete(req_base[iid], len(docs), df_par[iid], vec, dans)
            sc = mat @ q
            scores_emb[m][iid] = sc
            ordre = [int(i) for i in np.argsort(-sc, kind="stable")]
            rangs_par[m][iid] = rangs(ordre, t, fonctions[iid])
        print(f"{m} : {time.perf_counter() - t0:.0f} s", flush=True)

    # ---- métriques
    ids = [t["instance_id"] for t in taches]
    ids_fonc = [i for i in ids if fonctions[i]]

    def resume(nom: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for niveau, k, liste in (("fichier", 0, ids), ("fonction", 1, ids_fonc)):
            mref = metriques([rangs_par["reference_v4"][i][k] for i in liste])
            m = metriques([rangs_par[nom][i][k] for i in liste])
            out[niveau] = {
                "n": len(liste),
                **{
                    x: {"valeur": round(sum(m[x]) / len(liste), 4), "ic95": ic_bootstrap(m[x])}
                    for x in ("acc1", "acc5", "mrr")
                },
                "mcnemar_acc5_vs_reference": mcnemar(mref["acc5"], m["acc5"]),
            }
        return out

    resultats = {v: resume(v) for v in rangs_par}
    meilleur = max(modeles, key=lambda m: resultats[m]["fichier"]["mrr"]["valeur"])
    rangs_par["rrf_bm25_" + meilleur] = {}
    for t in taches:
        iid = t["instance_id"]
        n = len(t["symboles"])
        rb = np.empty(n)
        rb[np.argsort(-scores_ref[iid], kind="stable")] = np.arange(1, n + 1)
        re_ = np.empty(n)
        re_[np.argsort(-scores_emb[meilleur][iid], kind="stable")] = np.arange(1, n + 1)
        fus = 1 / (RRF_K + rb) + 1 / (RRF_K + re_)
        ordre = [int(i) for i in np.argsort(-fus, kind="stable")]
        rangs_par["rrf_bm25_" + meilleur][iid] = rangs(ordre, t, fonctions[iid])
    resultats["rrf_bm25_" + meilleur] = resume("rrf_bm25_" + meilleur)

    # ---- qualitatif
    voisins = {}
    for mot in MOTS_SONDES:
        voisins[mot] = {
            "word2vec": [w for w, _ in w2v.wv.most_similar(mot, topn=5)] if mot in w2v.wv else None,
            "fasttext": [w for w, _ in ft.wv.most_similar(mot, topn=5)],
            "glove": [w for w, _ in glove.most_similar(mot, topn=5)] if mot in glove else None,
        }
    toks_issues = [
        w
        for i in ids
        for w in sequence_mots(next(t["issue"] for t in taches if t["instance_id"] == i))
    ]
    voc_code = {w for p in phrases for w in p}
    hors_voc = {
        "issues_tokens": len(toks_issues),
        "issues_hors_glove": round(sum(w not in glove for w in toks_issues) / len(toks_issues), 4),
        "issues_hors_word2vec": round(
            sum(w not in w2v.wv for w in toks_issues) / len(toks_issues), 4
        ),
        "issues_hors_vocab_fasttext_mais_vecteur_par_sous_mots": round(
            sum(w not in ft.wv.key_to_index for w in toks_issues) / len(toks_issues), 4
        ),
        "vocab_code_mots": len(voc_code),
        "vocab_code_hors_glove": round(sum(w not in glove for w in voc_code) / len(voc_code), 4),
        "exemples_hors_glove": sorted(
            (
                w
                for w, c in Counter(w for p in phrases for w in p).most_common(3000)
                if w not in glove
            ),
        )[:25],
    }
    exemples_tokens = {}
    for ex in ("getUserNames", "parse_http_response", "HTTPServerError timed out while connecting"):
        base = split_identifiers(ex)
        exemples_tokens[ex] = {v: transformer(base, v) for v in VARIANTES}

    import gensim
    import nltk

    sortie = {
        "etiquette": "exploratoire",
        "taches": len(taches),
        "taches_avec_fonction_cible": len(ids_fonc),
        "controle_rang_v4_extraction": f"{controle}/{len(taches)}",
        "controle_rang_v4_reference_recalculee": f"{controle_recalcul}/{len(taches)}",
        "corpus_embeddings": {
            "phrases": len(phrases),
            "mots": n_mots,
            "vocab_word2vec": len(w2v.wv),
            "vocab_fasttext": len(ft.wv),
        },
        "reglages": {
            "dim": DIM,
            "epoques": EPOQUES,
            "fenetre": 5,
            "min_count": 2,
            "skipgram": True,
            "fasttext_ngrammes": [3, 6],
            "rrf_k": RRF_K,
            "glove": "glove-wiki-gigaword-100 (glove.6B.100d)",
        },
        "versions": {
            "python": sys.version.split()[0],
            "nltk": nltk.__version__,
            "gensim": gensim.__version__,
            "bm25s": bm25s.__version__,
            "numpy": np.__version__,
        },
        "resultats": resultats,
        "meilleur_embedding": meilleur,
        "voisins": voisins,
        "hors_vocabulaire": hors_voc,
        "exemples_tokens": exemples_tokens,
        "duree_s": round(time.perf_counter() - t0, 1),
    }
    (SORTIE / "resultats.json").write_text(
        json.dumps(sortie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: sortie[k]
                for k in (
                    "controle_rang_v4_extraction",
                    "controle_rang_v4_reference_recalculee",
                    "corpus_embeddings",
                    "duree_s",
                )
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
