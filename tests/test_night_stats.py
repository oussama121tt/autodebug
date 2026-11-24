"""Résumé de nuit (F4) : machine, incidents, causes, durées."""

from __future__ import annotations

from eval import night_stats as ns

RECS = {
    "a": {"llm_a1": {"ram_libre_mo": 900}, "libre_go_apres": 250.0, "cause_a1": "non reproduit",
          "duree_tache_s": 600.0, "a1": {"duree_totale_s": 400.0}},
    "b": {"llm_a1": {"ram_libre_mo": 300}, "libre_go_apres": 120.5, "cause_a1": "non reproduit",
          "duree_tache_s": 1200.0, "a1": {"duree_totale_s": 800.0}},
    "c": {"env_invalide": True, "cause_a1": "environnement invalide (référence non résolue)"},
}  # fmt: skip


def test_machine_minimums_et_non_mesure():
    m = ns.machine(RECS)
    assert m["ram_libre_min_mo"] == 300 and m["disque_libre_min_go"] == 120.5
    assert m["disque_libre_dernier_go"] == 120.5
    vide = ns.machine({"x": {}})
    assert vide["ram_libre_min_mo"] == "non mesuré" and vide["disque_libre_min_go"] == "non mesuré"


def test_causes_et_durees():
    assert ns.causes(RECS)["non reproduit"] == 2
    d = ns.durations(RECS)
    assert d["taches"] == 2 and d["mediane_tache_s"] == 900.0 and d["total_h"] == 0.5


def test_incidents_depuis_le_marqueur():
    log = "\n".join(
        [
            "[10:00:00] ancienne erreur d'infrastructure",
            "[23:03:37] === NUIT 1 ===",
            "[23:12:22] x : environnement invalide (référence False)",
            "[23:30:00] tâche normale",
            "[01:00:00] GARDE-FOU DISQUE : 20 Go",
        ]
    )
    inc = ns.incidents(log, since="=== NUIT")
    assert len(inc) == 2 and all("ancienne" not in ln for ln in inc)
