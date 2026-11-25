"""Évaluation T3' : parties sans GPU, sans Podman, sans llama-server."""

from __future__ import annotations

from eval import t3_eval, t3_stats

from autodebug.llm import LLMError
from autodebug.pipeline import RealSteps
from autodebug.schemas import ReproJudge


class Enregistreur:
    def __init__(self, reponse=None, erreur=False):
        self.appels, self.reponse, self.erreur = [], reponse, erreur

    def generate(self, node, model, variables=None, *, temperature=None):
        self.appels.append((node, variables))
        if self.erreur:
            raise LLMError("panne")
        return self.reponse or ReproJudge(coherent=True, raison="r")


def test_le_juge_differe_recoit_les_memes_variables_que_celui_de_l_agent(tmp_path):
    sortie = "x" * 3000 + "FIN"
    agent = Enregistreur()
    RealSteps(tmp_path, agent)._judge_repro("issue", "code", sortie)
    differe = t3_eval.EtapesSansJuge(tmp_path, Enregistreur())
    differe._judge_repro("issue", "code", sortie)
    assert agent.appels == [("judge_repro", differe.a_juger)]
    assert differe.llm.appels == []  # le modèle évalué n'est jamais juge


def _gen(**champs):
    base = {"instance_id": "t", "modele": "2b", "source": t3_eval.SOURCE, "v2_ok": True}
    base.update(detail="d", essais=[{}], a_juger={"issue": "i", "test": "c", "sortie": "s"})
    return {**base, **champs}


def test_verdicts_de_la_seconde_passe():
    oui = Enregistreur(ReproJudge(coherent=True, raison="oui"))
    non = Enregistreur(ReproJudge(coherent=False, raison="non"))
    assert t3_eval.juger_un(_gen(), oui, lambda: True)["ok"] is True
    assert t3_eval.juger_un(_gen(), non, lambda: True)["ok"] is False
    jamais = Enregistreur()
    sans_v2 = t3_eval.juger_un(_gen(v2_ok=False, a_juger=None), jamais, lambda: True)
    assert sans_v2["ok"] is False and jamais.appels == []
    infra = t3_eval.juger_un({"instance_id": "t", "infra": "pull"}, jamais, lambda: True)
    assert "ok" not in infra and infra["infra"] == "pull"
    assert t3_eval.juger_un(_gen(), Enregistreur(erreur=True), lambda: True)["ok"] is False


def test_juge_injoignable_n_est_pas_un_echec_du_modele():
    import pytest

    with pytest.raises(t3_eval.ErreurInfra):
        t3_eval.juger_un(_gen(), Enregistreur(erreur=True), lambda: False)


def test_conditions_identiques_et_juge_fixe():
    assert t3_eval.JUGE == "9b" and set(t3_eval.GGUF) == set(t3_eval.MODELES)
    assert (t3_eval.CTX, t3_eval.MAX_TOKENS) == (32768, 1500)


def test_statistiques_sur_les_taches_communes_seulement():
    donnees = {
        "2b": {"a": {"ok": False}, "b": {"ok": True}, "c": {"infra": "x"}},
        "2b-lora": {"a": {"ok": True}, "b": {"ok": True}, "c": {"ok": True}},
        "9b": {},
    }
    appariees = t3_stats.apparier(donnees)
    assert set(appariees["2b"]) == set(appariees["2b-lora"]) == {"a", "b"}
    m = t3_stats.mcnemar(appariees["2b"], appariees["2b-lora"])
    assert (m["base_echec_lora_ok"], m["base_ok_lora_echec"]) == (1, 0)
