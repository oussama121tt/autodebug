"""Chaînage de la nuit 2 : lancée seulement si la nuit 1 finit les 40 tâches avant 05:30."""

from __future__ import annotations

import datetime as dt

from scripts import chain_night2 as cn

LIMITE = dt.datetime(2026, 11, 25, 5, 30)
IDS = [f"t{i}" for i in range(40)]


def at(h: int, m: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, 25, h, m)


def test_lance_si_40_taches_avant_la_limite():
    ok, why = cn.decide(set(IDS), IDS, at(4, 10), LIMITE)
    assert ok and "40/40" in why


def test_ne_lance_pas_si_apres_la_limite():
    ok, why = cn.decide(set(IDS), IDS, at(5, 30), LIMITE)  # 05:30 pile : pas « avant »
    assert not ok and "limite" in why
    assert not cn.decide(set(IDS), IDS, at(7, 0), LIMITE)[0]


def test_ne_lance_pas_si_nuit_1_incomplete():
    ok, why = cn.decide(set(IDS[:39]), IDS, at(2, 0), LIMITE)
    assert not ok and "39/40" in why


def test_configuration_et_dossier_de_la_nuit_2():
    assert cn.CONFIG_NUIT2 == "secours,fenetres,repro"
    assert cn.DIR_NUIT1.name == "dev_easy_f3_secours+fenetres"
    assert len(cn.SET_FILE.read_text(encoding="utf-8").split()) == 40
