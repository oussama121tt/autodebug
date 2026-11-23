"""Comparaison par paires de deux configurations d'A1 sur dev_easy (F4)."""

from __future__ import annotations

from eval import compare_nuits as cn


def rec(resolu: bool | None, repro: bool = True, acc: bool = True, invalide: bool = False) -> dict:
    r: dict = {"env_invalide": invalide, "a1": {"reproduit": repro}, "localisation": {}}
    if resolu is not None:
        r["eval_a1"] = {"resolu": resolu, "resolu_ajuste": resolu}
    r["localisation"] = {"a1_acc5_fichier": acc, "a1_acc5_fonction": False}
    return r


def test_paires_et_mcnemar():
    a = {"t1": rec(True), "t2": rec(False), "t3": rec(True), "t4": rec(False), "t5": rec(True)}
    b = {"t1": rec(True), "t2": rec(True), "t3": rec(False), "t4": rec(True), "t6": rec(True)}
    out = cn.compare(a, b)
    assert out["paires"] == 4 and "t5" not in out["taches"] and "t6" not in out["taches"]
    m = out["mesures"]["resolu_strict"]
    assert (m["A_seul"], m["B_seul"]) == (1, 2)  # t3 ; t2 et t4
    assert m["A"]["k"] == 2 and m["B"]["k"] == 3 and m["paires_mesurees"] == 4
    assert m["mcnemar_p_exact"] == 1.0  # 3 paires discordantes : rien de significatif


def test_environnement_invalide_exclu_et_mesure_absente():
    a = {"t1": rec(True), "t2": rec(None, invalide=True)}
    b = {"t1": rec(None), "t2": rec(True)}  # t1 : pas d'évaluation côté B
    out = cn.compare(a, b)
    assert out["paires"] == 1  # t2 invalide d'un côté
    m = out["mesures"]["resolu_strict"]
    assert m["paires_mesurees"] == 0 and m["mcnemar_p_exact"] == "non mesuré"  # jamais un 0 inventé
    assert out["mesures"]["reproduction"]["paires_mesurees"] == 1


def test_noms_de_dossier():
    assert cn.tag("secours,fenetres") == "secours+fenetres"
