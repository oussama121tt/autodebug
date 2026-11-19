"""Test d'intégration RÉEL : llama-server (CPU) + Qwen3.5-2B. Ignoré si le serveur ne répond pas.

Vérifie le contrat du client : sortie validée par le schéma, journal JSONL complet, vitesses
reportées. Ne juge pas la qualité de l'explication (c'est le rôle de K5).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from autodebug.llm import LLMClient, LLMConfig
from autodebug.schemas import RootCause

URL = "http://127.0.0.1:8080"
CANDIDATE = "def to_bytes(size_kib):\n    return int(size_kib * KIB)\n"
REPRO = "def test_repro_kib():\n    assert to_bytes(1) == 1024\n"


@pytest.fixture(scope="module")
def client_ready() -> LLMClient:
    client = LLMClient(LLMConfig(base_url=URL, model="qwen3.5-2b", max_tokens=400, timeout_s=600))
    if not client.health():
        pytest.skip("llama-server absent sur 127.0.0.1:8080 (lancer le serveur CPU)")
    return client


@pytest.mark.llm_real
def test_explain_returns_valid_schema_and_journals(client_ready: LLMClient, tmp_path: Path) -> None:
    client_ready.log_path = tmp_path / "llm.jsonl"
    result = client_ready.generate(
        "explain",
        RootCause,
        {
            "issue": "to_bytes(1) renvoie 1000 au lieu de 1024.",
            "repro_test": REPRO,
            "candidates": "pkg/sizes.py::to_bytes (ligne 6)\n" + CANDIDATE,
        },
    )
    assert isinstance(result, RootCause)
    assert result.file and result.symbol and result.line >= 1
    lines = [json.loads(x) for x in client_ready.log_path.read_text(encoding="utf-8").splitlines()]
    assert lines and lines[-1]["ok"] is True
    rec = lines[-1]
    assert rec["node"] == "explain" and rec["completion_tokens"] and rec["duration_s"] > 0
    assert rec["timings"]["predicted_per_second"] > 0
