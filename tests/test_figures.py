"""Figures du rapport : génération CPU sur données factices, dans des dossiers temporaires.

Aucun résultat réel de ``final``, d'ablation, T3' ou du kit E n'est lu ici : les scripts
différés sont alimentés par des fichiers écrits dans ``tmp_path``, puis supprimés par pytest.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

FIGS_DIR = Path(__file__).resolve().parents[1] / "docs" / "rapport" / "figures"
if str(FIGS_DIR) not in sys.path:
    sys.path.insert(0, str(FIGS_DIR))

import fig_ablation  # noqa: E402
import fig_ensembles  # noqa: E402
import fig_explications  # noqa: E402
import fig_localisation  # noqa: E402
import fig_paires  # noqa: E402
import fig_resultats_final  # noqa: E402
import fig_schemas  # noqa: E402
import fig_t3_donnees  # noqa: E402
import fig_t3_resultats  # noqa: E402
import generer_toutes  # noqa: E402

CRITERES = ("cause", "emplacement", "preuves", "clarte")
MODELES = ("2b", "2b-lora", "9b")


def _json(path: Path, contenu: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _ligne_t3(source: str, repo: str, prompt: int, sortie: int) -> str:
    return json.dumps(
        {
            "instance_id": f"{repo.replace('/', '_')}-{prompt}",
            "source": source,
            "repo": repo,
            "n_prompt_tokens": prompt,
            "n_completion_tokens": sortie,
        }
    )


def _stat(valeur: float) -> dict:
    return {"valeur": valeur, "ic95": [max(0.0, valeur - 0.1), min(1.0, valeur + 0.1)]}


def _resume_loc200() -> dict:
    bloc: dict[str, object] = {}
    for i, variante in enumerate(("v1", "v4")):
        for j, metrique in enumerate(("acc1", "acc5", "mrr")):
            bloc[f"{variante}_{metrique}"] = _stat(0.4 + 0.05 * i + 0.01 * j)
    bloc["n"] = 4
    bloc["mcnemar_acc5"] = {"v1_seul": 1, "v4_seul": 0, "p_bilateral": 1.0}
    return {"ensemble_sha256": "a" * 64, "sans_les_exclues": bloc}


def _resume_paires(sha: str) -> dict:
    def variantes(acc1: float) -> dict:
        return {"acc1": acc1, "acc5": acc1 + 0.2, "rr": acc1 + 0.1}

    strates = {
        cle: {
            "n": n,
            "v1": variantes(0.4 + 0.05 * i),
            "v4": variantes(0.45 + 0.05 * i),
        }
        for i, (cle, n) in enumerate((("1", 2), ("2-5", 1), ("≥ 6", 1)))
    }
    return {
        "paires": {"total": 5, "mesurees": 4, "sha256": sha},
        "ventilation_n_fichiers": strates,
        "variantes": {"v1": variantes(0.5), "v4": variantes(0.55)},
    }


def _resume_final() -> dict:
    def regle(a0: int, a1: int) -> dict:
        return {
            "resolu_a0": f"{a0}/4 = {25 * a0} % [Wilson 95 % : 7 ; 57 %]",
            "resolu_a1": f"{a1}/4 = {25 * a1} % [Wilson 95 % : 15 ; 85 %]",
            "mcnemar": {"a0_seul": 0, "a1_seul": 1, "p_exact": 1.0},
        }

    return {
        "resume": {
            "regle_stricte": regle(1, 2),
            "regle_ajustee": regle(2, 2),
        }
    }


def _resume_ablation() -> dict:
    return {
        "resume": {
            "regle_stricte": {
                "mcnemar": {"a0_seul": 1, "a1_seul": 2, "p_exact": 0.5}
            }
        }
    }


def _stats_t3() -> dict:
    return {
        "source": "donnees factices",
        "modeles": {
            cle: {
                "n": 4,
                "reussites": i + 1,
                "taux": (i + 1) / 4,
                "ic95_wilson": [0.05 * i, 0.9],
            }
            for i, cle in enumerate(MODELES)
        },
        "mcnemar_2b_vs_2b_lora": {
            "paires_appariees": 4,
            "discordantes": 2,
            "base_ok_lora_echec": 1,
            "base_echec_lora_ok": 1,
            "p_exact_bilateral": 1.0,
        },
    }


def _score_explications() -> dict:
    notes = {
        source: {
            critere: {"n": 4, "moyenne": 6.0 + i, "ic95": [5.0 + i, 7.0 + i]}
            for i, critere in enumerate(CRITERES)
        }
        for source in ("A1", "reference")
    }
    return {
        "date": "2026-11-25",
        "n_taches": 4,
        "n_annotations": 8,
        "notes": {"agrege": notes},
        "preference": {
            "comptage": {"A1": 2, "reference": 1, "egalite": 1}
        },
    }


def _fake_root(tmp_path: Path) -> Path:
    """Racine de données entièrement factice, avec toutes les entrées attendues."""
    root = tmp_path / "donnees-factices"
    paires = root / "eval/sets/mined_pairs.jsonl"
    paires.parent.mkdir(parents=True)
    paires.write_text("\n".join('{"instance_id": "x"}' for _ in range(4)) + "\n", encoding="utf-8")
    sha = hashlib.sha256(paires.read_bytes()).hexdigest()

    _json(root / "eval/results/localize_bm25_loc200_resume.json", _resume_loc200())
    _json(root / "eval/results/loc_pairs/loc_pairs.json", _resume_paires(sha))
    _json(root / "eval/results/final.json", _resume_final())
    _json(root / "eval/results/ablation30_loc_complete.json", _resume_ablation())
    _json(root / "eval/results/ablation30_loc_bm25.json", _resume_ablation())

    train = root / "data/ft/t3_train.jsonl"
    val = root / "data/ft/t3_val.jsonl"
    train.parent.mkdir(parents=True)
    train.write_text(
        "\n".join(
            (
                _ligne_t3("swe_smith_py", "org/a", 100, 20),
                _ligne_t3("swe_smith_py", "org/b", 120, 25),
                _ligne_t3("swe_rebench", "org/c", 140, 30),
            )
        )
        + "\n",
        encoding="utf-8",
    )
    val.write_text(_ligne_t3("swe_rebench", "org/d", 110, 22) + "\n", encoding="utf-8")
    _json(root / "data/ft/t3_stats.json", {"cibles": {"uniques": 2, "max_occurrences": 1}})
    _json(root / "data/t3_eval/t3_stats.json", _stats_t3())
    _json(root / "data/explain_eval_test/scoring/score.json", _score_explications())

    sets_dir = root / "eval/sets"
    for nom in (
        "tuning.txt",
        "final.txt",
        "compare.txt",
        "ablation.txt",
        "loc200.txt",
        "synth60.txt",
        "dev_easy.txt",
    ):
        (sets_dir / nom).write_text("a\nb\n", encoding="utf-8")
    return root


def _assert_png_svg(dossier: Path, nom: str) -> None:
    assert (dossier / f"{nom}.png").is_file()
    assert (dossier / f"{nom}.svg").is_file()


def test_schemas_png_et_svg(tmp_path):
    noms = fig_schemas.generer(tmp_path)
    assert len(noms) == 10
    for nom in noms:
        _assert_png_svg(tmp_path, nom.removesuffix(".png"))


def test_localisation_factice(tmp_path):
    source = _json(tmp_path / "loc200.json", _resume_loc200())
    png, svg = fig_localisation.generer(tmp_path, source)
    assert png.name == "fig_localisation_loc200.png"
    assert svg.is_file()


def test_paires_factices_avec_empreinte(tmp_path):
    root = _fake_root(tmp_path)
    resume = root / "eval/results/loc_pairs/loc_pairs.json"
    paires = root / "eval/sets/mined_pairs.jsonl"
    png, svg = fig_paires.generer(tmp_path / "sortie", resume, paires)
    _assert_png_svg(tmp_path / "sortie", "fig_paires_stratifie")
    assert png.name == "fig_paires_stratifie.png" and svg.is_file()


def test_paires_refusent_une_empreinte_differente(tmp_path):
    root = _fake_root(tmp_path)
    resume = root / "eval/results/loc_pairs/loc_pairs.json"
    paires = tmp_path / "mined_pairs.jsonl"
    paires.write_text("autre\n", encoding="utf-8")
    try:
        fig_paires.generer(tmp_path / "sortie", resume, paires)
    except ValueError as exc:
        assert "mined_pairs.jsonl" in str(exc)
    else:
        raise AssertionError("une empreinte différente doit être refusée")


def test_t3_donnees_factices(tmp_path):
    root = _fake_root(tmp_path)
    noms = fig_t3_donnees.generer(
        tmp_path / "sortie",
        root / "data/ft/t3_train.jsonl",
        root / "data/ft/t3_val.jsonl",
        stats_path=root / "data/ft/t3_stats.json",
    )
    assert noms == ["fig_t3_sources.png", "fig_t3_longueurs.png", "fig_t3_depots.png"]
    for nom in noms:
        _assert_png_svg(tmp_path / "sortie", nom.removesuffix(".png"))


def test_ensembles_factices(tmp_path):
    root = _fake_root(tmp_path)
    png, _ = fig_ensembles.generer(tmp_path / "sortie", root / "eval/sets", verifier=False)
    assert png.name == "fig_ensembles_figes.png"
    _assert_png_svg(tmp_path / "sortie", "fig_ensembles_figes")


def test_figures_differees_sur_factifs(tmp_path):
    root = _fake_root(tmp_path)
    cas = (
        (
            fig_resultats_final.generer(tmp_path / "sortie", root / "eval/results/final.json"),
            "fig_resultats_final",
        ),
        (
            fig_ablation.generer(tmp_path / "sortie", root / "eval/results"),
            "fig_ablation_appariee",
        ),
        (
            fig_t3_resultats.generer(tmp_path / "sortie", root / "data/t3_eval/t3_stats.json"),
            "fig_t3_resultats",
        ),
        (
            fig_explications.generer(
                tmp_path / "sortie", root / "data/explain_eval_test/scoring/score.json"
            ),
            "fig_explications_scores",
        ),
    )
    for resultat, nom in cas:
        assert resultat is not None
        _assert_png_svg(tmp_path / "sortie", nom)


def test_figures_differees_ignorent_les_fichiers_absents(tmp_path):
    absent = tmp_path / "inexistant"
    assert fig_resultats_final.generer(tmp_path / "sortie", absent / "final.json") is None
    assert fig_ablation.generer(tmp_path / "sortie", absent) is None
    assert fig_t3_resultats.generer(tmp_path / "sortie", absent / "t3_stats.json") is None
    assert fig_explications.generer(tmp_path / "sortie", absent / "score.json") is None
    assert not (tmp_path / "sortie").exists()


def test_commande_unique_sur_donnees_factices(tmp_path):
    racine = _fake_root(tmp_path)
    sortie = tmp_path / "figures-factices"
    produits, ignores = generer_toutes.generer_toutes(
        sortie, data_root=racine, verifier=False
    )
    assert len(produits) == 20
    assert ignores == []
    for nom in produits:
        _assert_png_svg(sortie, nom.removesuffix(".png"))
