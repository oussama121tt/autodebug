"""Test précoce de la chaîne d'export de T3' (fusion, GGUF, Q4_K_M, chargement llama-server).

    training/.venv-ft/Scripts/python -m training.test_export training/out_t3/points/pas_87

Tourne à côté de l'entraînement sans toucher au GPU. Si la RAM libre passe sous 1 Go, le TEST est
interrompu (jamais l'entraînement). Les fichiers produits sont supprimés. Ne mesure rien sur la
qualité du modèle.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "training" / "out_t3_export_test"
BASE = ROOT / "data" / "llm" / "hf" / "Qwen3.5-2B"
LLAMA = ROOT / "data" / "tools" / "llama-cpp"
CONVERSION = ROOT / "data" / "tools" / "llama-cpp-src" / "llama.cpp-b12599"
RESULTAT = ROOT / "eval" / "results" / "t3" / "export_test.json"
SEUIL_RAM_MO = 1024
PORT = 8081


class RamBasse(Exception):
    pass


def fusionner(adaptateur: Path) -> None:
    """Processus enfant : mêmes fonctions que la fin de l'entraînement."""
    from training import train_lora_2b as t
    from transformers import AutoTokenizer

    args = argparse.Namespace(
        dry_run=False,
        model=str(BASE),
        lora_r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        llama_cpp_dir=CONVERSION,
        quantize_bin=LLAMA / "llama-quantize.exe",
    )
    tok = AutoTokenizer.from_pretrained(args.model)
    model, _ = t.build_model(args, tok, "peft")
    t.recharger_meilleur(model, adaptateur)
    fusion = OUT / "merged"
    model.merge_and_unload().save_pretrained(fusion, safe_serialization=True)
    tok.save_pretrained(fusion)
    del model
    print("fusion écrite", flush=True)
    print("GGUF", t.export_gguf(adaptateur, fusion, OUT, args), flush=True)


class Veille:
    def __init__(self) -> None:
        sys.path.insert(0, str(ROOT))
        from eval.e4_night import free_ram_mb

        self.lire = free_ram_mb
        self.minimum = free_ram_mb()

    def verifier(self) -> None:
        ram = self.lire()
        self.minimum = min(self.minimum, ram)
        if ram < SEUIL_RAM_MO:
            raise RamBasse(f"RAM libre {ram} Mo")


def arreter(p: subprocess.Popen) -> None:
    if p.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        p.wait(timeout=30)


def charger(gguf: Path, veille: Veille) -> dict:
    """llama-server sur le CPU seulement : le GPU appartient à l'entraînement."""
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "-1"}
    cmd = [str(LLAMA / "llama-server.exe"), "-m", str(gguf), "-c", "4096", "-ngl", "0"]
    cmd += ["--device", "none", "--host", "127.0.0.1", "--port", str(PORT)]
    with (OUT / "serveur.log").open("w", encoding="utf-8") as journal:
        p = subprocess.Popen(cmd, env=env, stdout=journal, stderr=subprocess.STDOUT)
        try:
            base = f"http://127.0.0.1:{PORT}"
            for _ in range(180):
                veille.verifier()
                if p.poll() is not None:
                    return {"charge": False, "detail": f"serveur arrêté, rc {p.returncode}"}
                try:
                    urllib.request.urlopen(base + "/health", timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            else:
                return {"charge": False, "detail": "pas prêt après 180 s"}
            corps = json.dumps({"prompt": "def test_", "n_predict": 8, "temperature": 0}).encode()
            req = urllib.request.Request(
                base + "/completion", corps, {"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=300) as r:
                texte = json.loads(r.read()).get("content", "")
            return {"charge": True, "completion": texte}
        finally:
            arreter(p)


def main(adaptateur: Path) -> int:
    veille = Veille()
    OUT.mkdir(parents=True, exist_ok=True)
    bilan: dict = {"adaptateur": adaptateur.as_posix(), "ram_libre_avant_mo": veille.minimum}
    t0 = time.perf_counter()
    try:
        with (OUT / "export.log").open("w", encoding="utf-8") as journal:
            cmd = [sys.executable, "-u", "-m", "training.test_export", str(adaptateur), "--fusion"]
            p = subprocess.Popen(cmd, cwd=ROOT, stdout=journal, stderr=subprocess.STDOUT)
            try:
                while p.poll() is None:
                    veille.verifier()
                    time.sleep(1)
            finally:
                arreter(p)
        gguf = OUT / "qwen3.5-2b-t3-q4_k_m.gguf"
        bilan["export_rc"] = p.returncode
        if p.returncode == 0 and gguf.is_file():
            bilan["gguf_q4_octets"] = gguf.stat().st_size
            bilan["llama_server"] = charger(gguf, veille)
        else:
            bilan["fin_du_journal"] = (OUT / "export.log").read_text(
                encoding="utf-8", errors="replace"
            )[-1500:]
    except RamBasse as exc:
        bilan["interrompu"] = str(exc)
    finally:
        bilan["ram_libre_min_mo"] = veille.minimum
        bilan["duree_s"] = round(time.perf_counter() - t0)
        shutil.rmtree(OUT, ignore_errors=True)
        bilan["fichiers_supprimes"] = not OUT.exists()
        RESULTAT.parent.mkdir(parents=True, exist_ok=True)
        RESULTAT.write_text(
            json.dumps(bilan, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps(bilan, ensure_ascii=False), flush=True)
    return 0 if bilan.get("llama_server", {}).get("charge") else 1


if __name__ == "__main__":
    dossier = Path(sys.argv[1]).resolve()
    if "--fusion" in sys.argv:
        fusionner(dossier)
    else:
        raise SystemExit(main(dossier))
