"""2B de base pour l'évaluation de T3' : la même chaîne que le LoRA fusionné, sans adaptateur.

    training/.venv-ft/Scripts/python -m training.export_base

Chargement en bf16 par transformers (comme à l'entraînement et à la fusion), sauvegarde, GGUF f16
puis Q4_K_M. Une conversion directe des poids d'origine différerait aussi hors LoRA (normes en
float32 arrondies en bf16 par la fusion, couche de prédiction multi-tokens absente du modèle
fusionné).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "llm" / "hf" / "Qwen3.5-2B"
OUT = ROOT / "training" / "out_t3"
CONVERSION = ROOT / "data" / "tools" / "llama-cpp-src" / "llama.cpp-b12599"
QUANTIFICATEUR = ROOT / "data" / "tools" / "llama-cpp" / "llama-quantize.exe"


def main() -> None:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    dossier = OUT / "base_bf16"
    model, info = AutoModelForCausalLM.from_pretrained(
        BASE, dtype=torch.bfloat16, device_map="cpu", output_loading_info=True
    )
    if info["missing_keys"]:
        raise SystemExit(f"poids non chargés : {sorted(info['missing_keys'])[:3]}")
    model.save_pretrained(dossier, safe_serialization=True)
    AutoTokenizer.from_pretrained(BASE).save_pretrained(dossier)
    del model
    f16 = OUT / "qwen3.5-2b-base-f16.gguf"
    cible = OUT / "qwen3.5-2b-base-q4_k_m.gguf"
    commande = [sys.executable, str(CONVERSION / "convert_hf_to_gguf.py"), str(dossier)]
    subprocess.run([*commande, "--outfile", str(f16), "--outtype", "f16"], check=True)
    subprocess.run([str(QUANTIFICATEUR), str(f16), str(cible), "Q4_K_M"], check=True)
    f16.unlink()
    shutil.rmtree(dossier)
    print(cible)


if __name__ == "__main__":
    main()
