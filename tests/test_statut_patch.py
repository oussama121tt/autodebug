"""Statut explicite du patch retenu : un patch sans reproduction valide est marqué NON VÉRIFIÉ."""

from __future__ import annotations

from autodebug.pipeline import STATUT_NON_VERIFIE, statut_patch


def test_pas_de_patch_retenu():
    assert statut_patch(None, True) == "aucun patch"
    assert statut_patch(None, False) == "aucun patch"


def test_patch_avec_reproduction_valide_est_verifie():
    assert statut_patch("greedy-t0", True) == "vérifié par reproduction"


def test_patch_sans_reproduction_valide_est_non_verifie():
    assert statut_patch("greedy-t0", False) == STATUT_NON_VERIFIE
    assert "NON VÉRIFIÉ" in STATUT_NON_VERIFIE
