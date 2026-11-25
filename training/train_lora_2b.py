"""T3' — LoRA bf16 de Qwen3.5-2B pour la génération d'un test de reproduction pytest.

La perte est calculée **uniquement sur la sortie** (`prompt` masqué par -100). Évaluation sur la
validation à chaque demi-époque, sauvegarde du meilleur adaptateur, export GGUF Q4_K_M.

Lancement GPU (à faire sur la machine GPU, jamais ici) :
    python -m training.train_lora_2b \
        --model Qwen/Qwen3.5-2B \
        --train-file data/ft/t3_train.jsonl \
        --val-file data/ft/t3_val.jsonl \
        --out-dir training/out_t3 \
        --epochs 2 --lr 2e-4 --lora-r 16 --lora-alpha 32 --lora-dropout 0.05 \
        --max-length 6144 --per-device-batch 1 --grad-accum 16 \
        --llama-cpp-dir /chemin/llama.cpp

Test à blanc CPU (quelques pas, petit modèle, aucun GPU/Podman/llama-server) :
    python -m training.train_lora_2b --dry-run --max-steps 2 \
        --model hf-internal-testing/tiny-random-LlamaForCausalLM
"""

from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import torch  # noqa: E402
from torch.utils.data import DataLoader, Dataset  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, get_linear_schedule_with_warmup  # noqa: E402


class ReproDataset(Dataset):
    """Paires prompt / complétion, avec masquage du prompt pour la perte."""

    def __init__(self, path: Path, tok: Any, max_length: int, limit: int | None = None) -> None:
        self.items: list[tuple[list[int], list[int]]] = []
        eos = tok.eos_token_id if tok.eos_token_id is not None and tok.eos_token_id >= 0 else 0
        rows = 0
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                prompt = tok.encode(row["prompt"], add_special_tokens=True)
                fin = tok.encode(row["completion"], add_special_tokens=False)
                fin = [*fin, eos][: max_length - len(prompt)]
                if not fin or len(prompt) + len(fin) > max_length:
                    continue
                self.items.append((prompt + fin, [-100] * len(prompt) + fin))
                rows += 1
                if limit is not None and rows >= limit:
                    break

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int) -> dict[str, list[int]]:
        ids, labels = self.items[i]
        return {"input_ids": ids, "labels": labels}


def collate(batch: list[dict[str, list[int]]], pad_id: int) -> dict[str, torch.Tensor]:
    long = max(len(x["input_ids"]) for x in batch)
    ids, labels, mask = [], [], []
    for x in batch:
        n = long - len(x["input_ids"])
        ids.append(x["input_ids"] + [pad_id] * n)
        labels.append(x["labels"] + [-100] * n)
        mask.append([1] * len(x["input_ids"]) + [0] * n)
    return {
        "input_ids": torch.tensor(ids, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
        "attention_mask": torch.tensor(mask, dtype=torch.long),
    }


def build_model(args: argparse.Namespace, tok: Any, backend: str) -> tuple[Any, str]:
    """Unsloth si disponible, sinon PEFT (+ TRL disponible pour l'option --trainer trl)."""
    dtype = torch.float32 if args.dry_run else torch.bfloat16
    if backend == "unsloth":
        from unsloth import FastLanguageModel

        model, _tok = FastLanguageModel.from_pretrained(
            model_name=args.model,
            max_seq_length=args.max_length,
            dtype=dtype,
            load_in_4bit=False,
        )
        model = FastLanguageModel.get_peft_model(
            model,
            r=args.lora_r,
            lora_alpha=args.lora_alpha,
            lora_dropout=args.lora_dropout,
            target_modules=[
                "q_proj",
                "k_proj",
                "v_proj",
                "o_proj",
                "gate_proj",
                "up_proj",
                "down_proj",
            ],
            bias="none",
            use_gradient_checkpointing="unsloth",
            random_state=42,
        )
        return model, "unsloth"
    from peft import LoraConfig, get_peft_model

    base = AutoModelForCausalLM.from_pretrained(
        args.model,
        torch_dtype=dtype,
        device_map="cpu" if args.dry_run else "auto",
    )
    config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )
    model = get_peft_model(base, config)
    return model, "peft"


def evaluate(model: Any, loader: DataLoader, device: torch.device) -> float:
    model.eval()
    total, n = 0.0, 0
    with torch.no_grad():
        for batch in loader:
            sortie = model(**{k: v.to(device) for k, v in batch.items()})
            total += float(sortie.loss.item()) * len(batch["input_ids"])
            n += len(batch["input_ids"])
    model.train()
    return total / max(1, n)


def train_manual(
    model: Any,
    tok: Any,
    train: DataLoader,
    val: DataLoader,
    args: argparse.Namespace,
    out: Path,
    device: torch.device,
) -> dict[str, Any]:
    model.gradient_checkpointing_enable()
    model.config.use_cache = False
    if hasattr(model, "enable_input_require_grads"):
        model.enable_input_require_grads()
    model.to(device)
    model.train()

    steps_epoch = max(1, math.ceil(len(train) / args.grad_accum))
    disponible = steps_epoch * args.epochs
    total_steps = disponible if args.max_steps == 0 else min(args.max_steps, disponible)
    half = max(1, total_steps // (2 * args.epochs))
    opt = torch.optim.AdamW(
        (p for p in model.parameters() if p.requires_grad), lr=args.lr, weight_decay=0.0
    )
    sched = get_linear_schedule_with_warmup(
        opt, num_warmup_steps=min(2, total_steps // 10), num_training_steps=total_steps
    )
    historique: list[dict[str, Any]] = []
    meilleur = float("inf")
    step = 0
    accum = 0
    arrete = False
    for _epoch in range(args.epochs):
        if arrete:
            break
        for batch in train:
            batch = {k: v.to(device) for k, v in batch.items()}
            sortie = model(**batch)
            (sortie.loss / args.grad_accum).backward()
            accum += 1
            if accum < args.grad_accum:
                continue
            torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            accum = 0
            if step % half == 0 or step == total_steps:
                loss_val = evaluate(model, val, device)
                ligne = {
                    "pas": step,
                    "demi_epoque": round(step / max(1, half) / 2, 2),
                    "perte_validation": round(loss_val, 6),
                }
                historique.append(ligne)
                print("validation", ligne, flush=True)
                if loss_val < meilleur:
                    meilleur = loss_val
                    best = out / "adapter_best"
                    model.save_pretrained(best)
                    tok.save_pretrained(best)
            if step >= total_steps:
                arrete = True
                break
    return {"historique": historique, "meilleure_perte_validation": meilleur, "pas": step}


def train_trl(
    model: Any,
    tok: Any,
    train: ReproDataset,
    val: ReproDataset,
    args: argparse.Namespace,
    out: Path,
) -> dict[str, Any]:
    """Voie TRL (repli sans Unsloth) : SFTTrainer, perte sur la complétion via le collateur."""
    from trl import SFTConfig, SFTTrainer

    cfg = SFTConfig(
        output_dir=str(out / "trl"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.per_device_batch,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        eval_strategy="steps",
        eval_steps=max(1, len(train) // (2 * args.epochs * args.grad_accum)),
        save_strategy="no",
        max_length=args.max_length,
        gradient_checkpointing=True,
        logging_steps=10,
        report_to=[],
        seed=42,
    )
    trainer = SFTTrainer(
        model=model,
        args=cfg,
        train_dataset=train,
        eval_dataset=val,
        processing_class=tok,
        data_collator=lambda batch: collate(batch, tok.pad_token_id or tok.eos_token_id),
    )
    trainer.train()
    trainer.model.save_pretrained(out / "adapter_best")
    tok.save_pretrained(out / "adapter_best")
    return {"voie": "trl", "pas": int(trainer.state.global_step)}


def export_gguf(adapter: Path, merged: Path, out: Path, args: argparse.Namespace) -> str:
    """Export Q4_K_M en deux phases : GGUF F16 puis `llama-quantize` (llama.cpp)."""
    if args.dry_run or not args.llama_cpp_dir:
        return "non mesuré : export GGUF non exécuté sans llama.cpp / sur CPU"
    racine = Path(args.llama_cpp_dir)
    script = racine / "convert_hf_to_gguf.py"
    if not script.is_file():
        raise SystemExit(f"convert_hf_to_gguf.py introuvable dans {racine}")
    quantificateurs = (
        racine / "build" / "bin" / "llama-quantize.exe",
        racine / "build" / "bin" / "llama-quantize",
        racine / "llama-quantize.exe",
        racine / "llama-quantize",
    )
    quantificateur = next((p for p in quantificateurs if p.is_file()), None)
    if quantificateur is None:
        raise SystemExit(f"llama-quantize introuvable sous {racine} (compiler llama.cpp)")
    intermediaire = out / "qwen3.5-2b-t3-f16.gguf"
    cible = out / "qwen3.5-2b-t3-q4_k_m.gguf"
    subprocess.run(
        [
            sys.executable,
            str(script),
            str(merged),
            "--outfile",
            str(intermediaire),
            "--outtype",
            "f16",
        ],
        check=True,
    )
    subprocess.run([str(quantificateur), str(intermediaire), str(cible), "Q4_K_M"], check=True)
    return str(cible)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="Qwen/Qwen3.5-2B")
    ap.add_argument("--train-file", type=Path, default=REPO_ROOT / "data/ft/t3_train.jsonl")
    ap.add_argument("--val-file", type=Path, default=REPO_ROOT / "data/ft/t3_val.jsonl")
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "training/out_t3")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backend", choices=("auto", "unsloth", "peft"), default="auto")
    ap.add_argument("--trainer", choices=("manual", "trl"), default="manual")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--lora-dropout", type=float, default=0.05)
    ap.add_argument("--max-length", type=int, default=6144)
    ap.add_argument("--per-device-batch", type=int, default=1)
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--max-steps", type=int, default=0, help="0 = toutes les étapes")
    ap.add_argument("--limit-train", type=int, default=None)
    ap.add_argument("--limit-val", type=int, default=None)
    ap.add_argument("--llama-cpp-dir", type=Path, default=None)
    args = ap.parse_args()

    random.seed(42)
    torch.manual_seed(42)
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    tok = AutoTokenizer.from_pretrained(args.model)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    if tok.pad_token_id is None or tok.pad_token_id < 0:
        tok.pad_token_id = 0
    train_ds = ReproDataset(args.train_file, tok, args.max_length, args.limit_train)
    val_ds = ReproDataset(args.val_file, tok, args.max_length, args.limit_val)
    print(f"Jeu d'entraînement : {len(train_ds)} ; validation : {len(val_ds)}", flush=True)
    if not len(train_ds) or not len(val_ds):
        raise SystemExit("Jeu vide : vérifier data/ft/t3_train.jsonl et t3_val.jsonl")

    backend = args.backend
    if backend == "auto":
        try:
            import unsloth  # noqa: F401

            backend = "unsloth"
        except ImportError:
            backend = "peft"
    model, backend_reel = build_model(args, tok, backend)

    if args.trainer == "trl" and backend_reel == "peft":
        resultat = train_trl(model, tok, train_ds, val_ds, args, out)
    else:
        coll = lambda batch: collate(batch, tok.pad_token_id or tok.eos_token_id)  # noqa: E731
        train_loader = DataLoader(
            train_ds, batch_size=args.per_device_batch, shuffle=True, collate_fn=coll
        )
        val_loader = DataLoader(
            val_ds, batch_size=args.per_device_batch, shuffle=False, collate_fn=coll
        )
        device = torch.device("cpu" if args.dry_run or not torch.cuda.is_available() else "cuda")
        print(f"Backend={backend_reel}, device={device}", flush=True)
        resultat = train_manual(model, tok, train_loader, val_loader, args, out, device)

    merged = out / "merged"
    modele_a_fusionner = model
    if hasattr(model, "merge_and_unload"):
        modele_a_fusionner = model.merge_and_unload()
    if not args.dry_run:
        modele_a_fusionner.save_pretrained(merged, safe_serialization=True)
        tok.save_pretrained(merged)
    else:
        merged.mkdir(parents=True, exist_ok=True)
        (merged / "NOTE.txt").write_text(
            "Fusion GGUF non mesurée sur CPU (test à blanc).", encoding="utf-8", newline="\n"
        )
    gguf = export_gguf(out / "adapter_best", merged, out, args)
    rapport = {
        "modele": args.model,
        "backend": backend_reel,
        "hyperparametres": {
            "r": args.lora_r,
            "alpha": args.lora_alpha,
            "dropout": args.lora_dropout,
            "lr": args.lr,
            "epochs": args.epochs,
            "max_length": args.max_length,
            "batch_effectif": args.per_device_batch * args.grad_accum,
            "gradient_checkpointing": True,
            "perte": "completion_only",
        },
        "resultat": resultat,
        "adaptateur": str(out / "adapter_best"),
        "fusion": str(merged),
        "gguf_q4_k_m": gguf,
        "dry_run": args.dry_run,
    }
    (out / "train_report.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    if args.dry_run and (out / "trl").exists():
        shutil.rmtree(out / "trl")
    print("Rapport :", out / "train_report.json", flush=True)


if __name__ == "__main__":
    main()
