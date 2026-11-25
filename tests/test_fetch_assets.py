"""scripts/fetch_assets.py : lecture du lock, sélection par groupe, extraction sûre (N1)."""

from __future__ import annotations

import hashlib
import json
import zipfile

import pytest
from scripts import fetch_assets as fa


def _actif(nom: str, groupe: str, **extra) -> dict:
    base = {
        "nom": nom,
        "groupe": groupe,
        "fichier": f"{nom}.gguf",
        "taille": 3,
        "sha256": "a" * 64,
        "destination": "llm",
    }
    base.update(extra)
    return base


def test_lock_file_is_valid_and_pins_every_asset():
    actifs = fa.load_lock()
    assert len(actifs) >= 5
    for a in actifs:
        assert len(a["sha256"]) == 64
        assert a["taille"] > 0
        assert a["groupe"] in fa.GROUPES
        # chaque actif est épinglé : révision Hugging Face ou build GitHub explicite
        assert "revision" in a or "source" in a
        formes = ("/resolve/", "/releases/download/", "/archive/refs/tags/")
        assert any(f in fa.url_of(a) for f in formes)


def test_default_group_n1_is_binary_and_2b_only():
    noms = {a["nom"] for a in fa.select(fa.load_lock(), "n1")}
    assert noms == {"llama-cpp-cuda13.5-bin", "cudart-cuda13.5", "qwen3.5-2b-q4_k_m"}


def test_select_all_and_unknown_group():
    actifs = fa.load_lock()
    assert fa.select(actifs, "all") == actifs
    with pytest.raises(fa.AssetError):
        fa.select(actifs, "n9")


def test_load_lock_rejects_malformed_hash(tmp_path):
    lock = tmp_path / "assets.lock"
    lock.write_text(json.dumps({"actifs": [_actif("x", "n1", sha256="abc")]}), encoding="utf-8")
    with pytest.raises(fa.AssetError, match="SHA-256"):
        fa.load_lock(lock)


def test_load_lock_rejects_missing_field(tmp_path):
    lock = tmp_path / "assets.lock"
    bad = _actif("x", "n1")
    del bad["taille"]
    lock.write_text(json.dumps({"actifs": [bad]}), encoding="utf-8")
    with pytest.raises(fa.AssetError, match="taille"):
        fa.load_lock(lock)


def test_etat_reports_missing_then_hash_ok(tmp_path):
    payload = b"abc"
    actif = _actif("x", "n1", taille=len(payload), sha256=hashlib.sha256(payload).hexdigest())
    assert fa.etat(actif, tmp_path) == "à télécharger"
    target = fa.cible(actif, tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(payload)
    assert fa.etat(actif, tmp_path) == "présent, hash OK"
    target.write_bytes(b"xyz")  # même taille, mauvais contenu
    assert fa.etat(actif, tmp_path) == "présent, HASH DIFFÉRENT"


def test_extrait_refuses_path_traversal(tmp_path):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../evil.txt", "x")
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(fa.AssetError, match="hors destination"):
        fa.extrait(archive, dest)
    assert not (tmp_path / "evil.txt").exists()


def test_extrait_extracts_regular_archive(tmp_path):
    archive = tmp_path / "ok.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("bin/llama-server.exe", "exe")
    dest = tmp_path / "dest"
    dest.mkdir()
    fa.extrait(archive, dest)
    assert (dest / "bin" / "llama-server.exe").read_text() == "exe"
