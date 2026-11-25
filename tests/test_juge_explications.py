"""Juge des explications et version de référence : parties pures, sans LLM ni réseau."""

from __future__ import annotations

import json

import pytest
from eval.explain_eval import baseline_explain as be
from eval.explain_eval import juge


def test_prompt_du_juge_est_celui_fige():
    texte = juge.prompt_fige()
    assert "{patch}" in texte and "mapping" not in texte


def test_prompt_modifie_refuse(tmp_path):
    p = tmp_path / "p.md"
    p.write_text("autre", encoding="utf-8")
    with pytest.raises(SystemExit):
        juge.prompt_fige(p)


def test_construire_ne_remplace_pas_les_accolades_des_donnees():
    paire = {"issue": "voir {patch}", "candidats": ["a.py::f"], "patch": "P", "A": "{B}", "B": "b"}
    out = juge.construire("{issue}|{candidats}|{patch}|{A}|{B}|fin", paire)
    assert out == "voir {patch}|a.py::f|P|{B}|b|fin"


def test_lire_reponse_prend_le_dernier_objet_valide():
    notes = {c: 3 for c in juge.CLES}
    contenu = 'brouillon {"x": 1}\n' + json.dumps({"notes": notes, "preference": "egalite"})
    assert juge.lire_reponse(contenu)["notes"] == notes
    for mauvais in (
        {**notes, "A_cause": 0},
        {**notes, "A_cause": True},
        {k: v for k, v in notes.items() if k != "B_clarte"},
    ):
        with pytest.raises(ValueError):
            juge.lire_reponse(json.dumps({"notes": mauvais, "preference": "A"}))


def test_top_candidats_repli_bm25():
    assert be.top_candidats({"a1": {"candidats": list("abcdefg")}}) == (
        list("abcde"),
        "localisation A1",
    )
    assert be.top_candidats({"a1": {"candidats": [], "bm25_top": ["x"]}}) == (["x"], "BM25 seul")
    assert be.top_candidats({}) == ([], "BM25 seul")
