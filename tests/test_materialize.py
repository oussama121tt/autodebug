"""eval/synth/materialize.py : contrôles purs (sans clone ni venv)."""

from __future__ import annotations

import pytest
from eval.synth import materialize as m


def test_journal_accepted_names_match_synth60():
    rows = m.accepted_rows("boltons")
    names = m.expected_names(rows)
    assert len(names) == 15
    # la liste issue du journal a exactement le SHA-256 figé et le contenu de synth60.txt
    assert m.check_set(names) == m.SYNTH60_SHA256


def test_accepted_rows_refuses_duplicate_keys():
    row = {"accepted": True, "library": "boltons", "case": "boltons-001", "key": "k"}
    with pytest.raises(m.MaterializeError, match="dupliquée"):
        m.accepted_rows("boltons", [row, dict(row, case="boltons-002")])


def test_check_set_refuses_wrong_list():
    with pytest.raises(m.MaterializeError, match="SHA-256"):
        m.check_set(["boltons-001"])
