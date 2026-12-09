"""Validité de dev_easy, dev_easy_v2 et redémarrages de llama-server (F4, analyses du matin)."""

from __future__ import annotations

import pytest
from eval import build_dev_easy_v2 as b2
from eval import dev_easy_validity as dv
from eval import night_stats as ns
from eval.inventory_full import FullTask

# ---------- validité ----------


def rec_invalide(**kw) -> dict:
    return {"env_invalide": True, "harnais_install_rc": 1, **kw}


def test_causes_d_invalidite():
    assert dv.cause_invalidite({"erreur_infra": "x"}) == "erreur d'infrastructure"
    assert dv.cause_invalidite(rec_invalide()) == "installation échouée"
    assert (
        dv.cause_invalidite({"controle": {"vide_resolu": True}}) == "le patch vide résout la tâche"
    )
    ctl = {"reference_resolu": False, "reference_detail": {"raison": None}}
    assert dv.cause_invalidite({"controle": ctl}) == "la référence ne passe pas les tests"
    assert dv.cause_invalidite({}) == "non mesuré"


def test_taux_et_seuil_de_25_pour_cent():
    ids = [f"r__t-{i}" for i in range(8)]
    recs = {ids[0]: {}, ids[1]: {}, ids[2]: {}, ids[3]: rec_invalide(), ids[4]: rec_invalide()}
    out = dv.analyse(ids, recs, filtered=set(ids[:4]))
    assert out["traitees"] == 5 and out["invalides"] == 2
    assert out["taux_invalides_parmi_traitees"] == 0.4 and out["dev_easy_v2_requis"] is True
    assert out["invalides_dans_filtered"] == 1 and out["invalides_hors_filtered"] == [ids[4]]
    assert out["detail"][5]["etat"] == "non traitée"  # pas de checkpoint : jamais comptée invalide
    ok = dv.analyse(ids, {ids[0]: {}, ids[1]: {}, ids[2]: {}, ids[3]: rec_invalide()}, set(ids))
    assert (
        ok["taux_invalides_parmi_traitees"] == 0.25 and ok["dev_easy_v2_requis"] is False
    )  # pas >


def test_aucune_tache_traitee_pas_de_taux_invente():
    out = dv.analyse(["r__t-1"], {}, set())
    assert out["taux_invalides_parmi_traitees"] is None and out["dev_easy_v2_requis"] is False


def test_les_40_de_dev_easy_sont_dans_le_split_filtered():
    """Constat réel de cette copie : l'hypothèse « tâches hors filtered » ne tient pas."""
    ids = [x for x in dv.SET_FILE.read_text(encoding="utf-8").split() if x]
    try:
        filtered = dv.filtered_ids()
    except Exception:
        pytest.skip("parquet filtered absent (data/raw non téléchargé)")
    assert len(ids) == 40 and all(i in filtered for i in ids)


# ---------- dev_easy_v2 ----------


def task(i: int, repo: str, *, eligible: bool = True) -> FullTask:
    owner, name = repo.split("/")
    return FullTask(
        instance_id=f"{owner}__{name}-{i}",
        repo=repo,
        pr_url=f"https://github.com/{repo}/pull/{i}",
        created_at="2024-01-01",
        docker_image="img",
        n_fail_to_pass=1,
        patch_files=1,
        patch_py_files=1,
        patch_hunks=1 if eligible else 3,
        patch_added_lines=1,
        patch_removed_lines=1,
    )


POOL = [task(i, f"o{i % 30}/p{i % 30}") for i in range(1, 400)] + [task(900, "z/z", eligible=False)]


def test_v2_reutilise_exclut_et_plafonne():
    reused = ["o1__p1-1", "o1__p1-31", "o1__p1-61"]  # déjà 3 pour le dépôt o1/p1
    excluded = {"o2__p2-2", "o2__p2-32"}
    ids, new = b2.choose(POOL, excluded, set(), reused)
    assert len(ids) == 40 and ids == sorted(ids) and set(reused) <= set(ids)
    assert not (set(new) & excluded) and "z__z-900" not in ids  # exclus et non éligibles
    assert not any(
        i.startswith("o1__p1-") for i in new
    )  # plafond de 3 par dépôt, réutilisées comprises
    from collections import Counter

    assert max(Counter(b2.repo_of(i) for i in ids).values()) <= 3


def test_v2_deterministe_et_graine_42():
    a = b2.choose(POOL, set(), set(), [])
    assert a == b2.choose(POOL, set(), set(), [])
    assert a != b2.choose(POOL, set(), set(), [], seed=7)


def test_v2_exclut_par_url_de_pr_et_echoue_si_pas_assez():
    urls = {t.pr_url for t in POOL if t.instance_id.startswith("o3__")}
    ids, _ = b2.choose(POOL, set(), urls, [])
    assert not any(i.startswith("o3__") for i in ids)
    with pytest.raises(RuntimeError):
        b2.choose(POOL[:20], set(), set(), [])


def test_v2_refuse_de_reecrire_un_fichier_fige(tmp_path, monkeypatch):
    f = tmp_path / "dev_easy_v2.txt"
    f.write_text("deja\n", encoding="utf-8")
    monkeypatch.setattr(b2, "OUT_SET", f)
    assert b2.main() == 2 and f.read_text(encoding="utf-8") == "deja\n"


def test_taches_valides_et_passees():
    assert b2.valid_processed({"a": {}, "b": {"env_invalide": True}, "c": {"a1": {}}}) == ["a", "c"]


# ---------- redémarrages de llama-server ----------

LOG = "\n".join(
    [
        "[22:00:00] ancien",
        "[23:03:37] === NUIT 1 ===",
        "[23:12:32] [2/40] t2",
        "[23:16:20] llama-server injoignable : relance",
        "[23:17:14] t2 : A1 (RAM libre 4643 Mo)",
        "[01:00:00] llama-server injoignable (RAM libre 800 Mo) : relance",
        "[01:01:00] t5 : A1 (RAM libre 800 Mo)",
        "[02:00:00] RAM libre 450 Mo < 500 : llama-server relancé en contexte 16384",
        "[02:01:00] t9 : A1 (RAM libre 450 Mo)",
    ]
)


def test_redemarrages_ram_avant_chacun_et_demarrage_initial():
    out = ns.restarts(LOG, since="=== NUIT")
    assert out["redemarrages_total"] == 3 and out["redemarrages_hors_demarrage_initial"] == 2
    d = out["detail"]
    assert (
        d[0]["initial"] and d[0]["ram_libre_avant_mo"] == 4643
    )  # lue dans la ligne agent suivante
    assert d[1]["ram_libre_avant_mo"] == 800 and not d[1]["initial"]
    assert d[2]["ram_libre_avant_mo"] == 450 and "16k" in d[2]["type"]
    assert out["probleme_memoire"] is False  # 2 autres redémarrages : pas plus de 2


def test_plus_de_deux_redemarrages_signale_un_probleme_de_memoire():
    extra = LOG + "\n[03:00:00] llama-server injoignable (RAM libre 300 Mo) : relance"
    out = ns.restarts(extra, since="=== NUIT")
    assert out["redemarrages_hors_demarrage_initial"] == 3 and out["probleme_memoire"] is True
    assert "contexte 16k" in out["proposition"] and "mem_limit" in out["proposition"]
