"""T3' — LoRA bf16 de Qwen3.5-2B pour la génération d'un test de reproduction pytest.

La perte est calculée **uniquement sur la sortie** (`prompt` masqué par -100). Évaluation sur la
validation à chaque demi-époque, sauvegarde du meilleur adaptateur, export GGUF Q4_K_M.

Arrêt anticipé (patience 1) à partir de la fin de l'époque 1 ; le meilleur adaptateur est gardé.

À chaque demi-époque : adaptateur dans ``points/pas_N`` et état d'optimisation (``--resume``
reprend là ; l'aléa du dropout n'est pas restauré).

Chaque exemple est mis au format de la conversation servie à l'inférence (gabarit du tokenizer,
raisonnement désactivé, comme ``autodebug.llm``). Sorties : ``pertes.jsonl`` (courbes
d'entraînement et de validation) et ``train_report.json`` (débit, durée, pic de VRAM). La fusion
exporte le **meilleur** adaptateur, pas celui du dernier pas.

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
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import torch  # noqa: E402
from torch.utils.data import DataLoader, Dataset, Sampler  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, get_linear_schedule_with_warmup  # noqa: E402


def encoder_prompt(tok: Any, prompt: str) -> list[int]:
    """Tokens du prompt tel que llama-server le présente au modèle (sans réflexion)."""
    if tok.chat_template is None:  # modèle jouet du test à blanc seulement
        return tok.encode(prompt, add_special_tokens=True)
    texte = tok.apply_chat_template(
        [{"role": "user", "content": prompt}],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    return tok.encode(texte, add_special_tokens=False)


class ReproDataset(Dataset):
    """Paires prompt / complétion, avec masquage du prompt pour la perte.

    Un exemple plus long que ``max_length`` est écarté et compté, jamais tronqué.
    """

    def __init__(self, path: Path, tok: Any, max_length: int, limit: int | None = None) -> None:
        self.items: list[tuple[list[int], list[int]]] = []
        self.trop_longs = 0
        eos = tok.eos_token_id if tok.eos_token_id is not None and tok.eos_token_id >= 0 else 0
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                prompt = encoder_prompt(tok, row["prompt"])
                fin = [*tok.encode(row["completion"], add_special_tokens=False), eos]
                if len(prompt) + len(fin) > max_length:
                    self.trop_longs += 1
                    continue
                self.items.append((prompt + fin, [-100] * len(prompt) + fin))
                if limit is not None and len(self.items) >= limit:
                    break

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int) -> dict[str, list[int]]:
        ids, labels = self.items[i]
        return {"input_ids": ids, "labels": labels}


class OrdreReprenable(Sampler):
    """Ordre mélangé propre à chaque époque (graine 42 + époque), reprenable au milieu."""

    def __init__(self, n: int) -> None:
        self.n, self.epoque, self.saut = n, 0, 0

    def regler(self, epoque: int, saut: int) -> None:
        self.epoque, self.saut = epoque, saut

    def __iter__(self):
        g = torch.Generator().manual_seed(42 + self.epoque)
        return iter(torch.randperm(self.n, generator=g).tolist()[self.saut :])

    def __len__(self) -> int:
        return self.n


def dernier_point(out: Path) -> Path | None:
    """Dernière sauvegarde complète (``etat.pt`` est écrit en dernier)."""
    points = [p.parent for p in out.glob("points/pas_*/etat.pt")]
    return max(points, key=lambda p: int(p.name.split("_")[1]), default=None)


def doit_arreter(pas: int, pas_par_epoque: int, perte: float, meilleure: float) -> bool:
    """Arrêt anticipé, patience 1 : à partir de la fin de l'époque 1, une perte de validation de
    demi-époque supérieure à la meilleure des demi-époques précédentes arrête l'entraînement."""
    return pas >= pas_par_epoque and perte > meilleure


def sauver_point(model: Any, out: Path, etat: dict[str, Any]) -> None:
    """Adaptateur de la demi-époque (gardé) et état d'optimisation (seul le dernier est gardé)."""
    point = out / "points" / f"pas_{etat['pas']}"
    model.save_pretrained(point)
    torch.save(etat, point / "etat.tmp")
    os.replace(point / "etat.tmp", point / "etat.pt")
    for ancien in out.glob("points/pas_*/etat.pt"):
        if ancien.parent != point:
            ancien.unlink()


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

    base, info = AutoModelForCausalLM.from_pretrained(
        args.model,
        dtype=dtype,
        device_map="cpu",  # déplacé ensuite en entier : pas de déport silencieux sur CPU
        output_loading_info=True,
    )
    manquants = sorted(info["missing_keys"])
    if manquants:
        raise SystemExit(
            f"{len(manquants)} poids non chargés (ex. {manquants[:3]}) : le modèle serait aléatoire"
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


def perte_reponse(model: Any, batch: dict[str, torch.Tensor]) -> torch.Tensor:
    """Même perte que ``model(**batch).loss`` (moyenne sur les positions de la réponse), mais la
    couche de sortie n'est appliquée qu'à ces positions : les logits du prompt, masqués, ne
    tiendraient pas dans les 8 Go (vocabulaire x longueur)."""
    labels = batch["labels"]
    long = labels.shape[1]
    debut = int((labels != -100).any(dim=0).nonzero()[0]) - 1  # logit qui prédit la 1re cible
    sortie = model(
        input_ids=batch["input_ids"],
        attention_mask=batch["attention_mask"],
        logits_to_keep=long - debut,
        use_cache=False,
    )
    logits = sortie.logits[:, :-1].float()
    return torch.nn.functional.cross_entropy(
        logits.reshape(-1, logits.shape[-1]), labels[:, debut + 1 :].reshape(-1), ignore_index=-100
    )


def evaluate(model: Any, loader: DataLoader, device: torch.device) -> float:
    model.eval()
    total, n = 0.0, 0
    with torch.no_grad():
        for batch in loader:
            perte = perte_reponse(model, {k: v.to(device) for k, v in batch.items()})
            total += float(perte.item()) * len(batch["input_ids"])
            n += len(batch["input_ids"])
    model.train()
    if device.type == "cuda":
        torch.cuda.empty_cache()  # rend les blocs de l'évaluation avant la passe arrière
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
    point = dernier_point(out) if args.resume else None
    etat: dict[str, Any] = {}
    if point is not None:
        from peft import load_peft_weights, set_peft_model_state_dict

        etat = torch.load(point / "etat.pt", map_location="cpu", weights_only=True)
        set_peft_model_state_dict(model, load_peft_weights(str(point), device="cpu"))
    elif (out / "points").exists():
        shutil.rmtree(out / "points")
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
    cuda = device.type == "cuda"
    if cuda:
        # Erreur mémoire plutôt que débordement silencieux dans la RAM partagée (Windows).
        torch.cuda.set_per_process_memory_fraction(args.vram_fraction)
        torch.cuda.reset_peak_memory_stats()
    journal = out / "pertes.jsonl"
    if etat:
        opt.load_state_dict(etat["optimiseur"])
        sched.load_state_dict(etat["planning"])
    else:
        journal.write_text("", encoding="utf-8")

    def noter(ligne: dict[str, Any]) -> None:
        with journal.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(ligne) + "\n")
        print(ligne, flush=True)

    def pic_vram() -> float | None:
        return round(torch.cuda.max_memory_reserved() / 1e9, 2) if cuda else None

    historique: list[dict[str, Any]] = etat.get("historique", [])
    if etat:
        initiale = etat["initiale"]
        noter({"reprise_au_pas": etat["pas"]})
    else:
        initiale = evaluate(model, val, device)
        noter({"pas": 0, "perte_validation": round(initiale, 6)})
    meilleur = etat.get("meilleur", float("inf"))
    step, accum, tokens = etat.get("pas", 0), 0, etat.get("tokens", 0)
    pertes: list[float] = []
    duree_train = etat.get("duree_s", 0.0)
    debut_epoque, faits = etat.get("epoque", 0), etat.get("lots_faits", 0)
    arret = etat.get("arret_anticipe")
    t0 = time.perf_counter()
    for epoque in range(debut_epoque, args.epochs):
        if step >= total_steps or arret:
            break
        saut = faits if epoque == debut_epoque else 0
        train.sampler.regler(epoque, saut * args.per_device_batch)
        restants = len(train) - saut
        if not restants:
            continue
        for batch in train:
            restants -= 1
            tokens += int(batch["attention_mask"].sum())
            batch = {k: v.to(device) for k, v in batch.items()}
            perte = perte_reponse(model, batch)
            (perte / args.grad_accum).backward()
            pertes.append(float(perte.item()))
            accum += 1
            if cuda:
                torch.cuda.empty_cache()  # longueurs variables : évite la fragmentation (8 Go)
            # Le dernier lot incomplet de l'époque fait aussi un pas.
            if accum < args.grad_accum and restants:
                continue
            torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            accum = 0
            fin_demi = step % half == 0 or step == total_steps
            if step % 5 == 0 or fin_demi:
                ecoule = duree_train + time.perf_counter() - t0
                noter(
                    {
                        "pas": step,
                        "total": total_steps,
                        "perte_entrainement": round(sum(pertes) / len(pertes), 6),
                        "tokens_par_s": round(tokens / ecoule, 1),
                        "duree_s": round(ecoule, 1),
                        "pic_vram_go": pic_vram(),
                    }
                )
                pertes = []
            if fin_demi:
                duree_train += time.perf_counter() - t0
                loss_val = evaluate(model, val, device)
                ligne = {"pas": step, "perte_validation": round(loss_val, 6)}
                historique.append(ligne)
                noter(ligne)
                if doit_arreter(step, steps_epoch, loss_val, meilleur):
                    arret = {"pas": step, "perte_validation": ligne["perte_validation"]}
                    noter({"arret_anticipe": arret})
                if loss_val < meilleur:
                    meilleur = loss_val
                    best = out / "adapter_best"
                    model.save_pretrained(best)
                    tok.save_pretrained(best)
                sauver_point(
                    model,
                    out,
                    {
                        "pas": step,
                        "epoque": epoque,
                        "lots_faits": len(train) - restants,
                        "tokens": tokens,
                        "duree_s": duree_train,
                        "meilleur": meilleur,
                        "initiale": initiale,
                        "historique": historique,
                        "arret_anticipe": arret,
                        "optimiseur": opt.state_dict(),
                        "planning": sched.state_dict(),
                    },
                )
                if args.stop_apres and step >= args.stop_apres:
                    raise SystemExit(f"arrêt demandé au pas {step} (reprise : --resume)")
                t0 = time.perf_counter()
            if step >= total_steps or arret:
                break
    duree_train += time.perf_counter() - t0
    return {
        "perte_validation_initiale": round(initiale, 6),
        "historique": historique,
        "meilleure_perte_validation": meilleur,
        "pas": step,
        "pas_prevus": total_steps,
        "arret_anticipe": arret,
        "tokens_entrainement": tokens,
        "duree_entrainement_s": round(duree_train, 1),
        "tokens_par_s": round(tokens / duree_train, 1) if duree_train else None,
        "pic_vram_reservee_go": pic_vram(),
        "pic_vram_allouee_go": round(torch.cuda.max_memory_allocated() / 1e9, 2) if cuda else None,
    }


def recharger_meilleur(model: Any, adapter: Path) -> None:
    """Remet dans le modèle les poids du meilleur adaptateur (sur CPU) avant la fusion."""
    from peft import load_peft_weights, set_peft_model_state_dict

    model.to("cpu")
    set_peft_model_state_dict(model, load_peft_weights(str(adapter), device="cpu"))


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
        args.quantize_bin,
        racine / "build" / "bin" / "llama-quantize.exe",
        racine / "build" / "bin" / "llama-quantize",
        racine / "llama-quantize.exe",
        racine / "llama-quantize",
    )
    quantificateur = next((p for p in quantificateurs if p and p.is_file()), None)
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


def relatif(chemin: Path | str) -> str:
    """Chemin relatif au dépôt quand c'est possible (le rapport est publié)."""
    racine = str(REPO_ROOT) + os.sep
    return str(chemin).removeprefix(racine).replace(os.sep, "/")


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
    ap.add_argument("--resume", action="store_true", help="reprendre à la dernière demi-époque")
    ap.add_argument("--stop-apres", type=int, default=0, help="arrêt après ce pas (test)")
    ap.add_argument("--vram-fraction", type=float, default=0.97)
    ap.add_argument("--llama-cpp-dir", type=Path, default=None)
    ap.add_argument("--quantize-bin", type=Path, default=None, help="llama-quantize déjà compilé")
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
    print(
        f"Jeu d'entraînement : {len(train_ds)} (écartés, trop longs : {train_ds.trop_longs}) ; "
        f"validation : {len(val_ds)} (écartés : {val_ds.trop_longs})",
        flush=True,
    )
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
            train_ds,
            batch_size=args.per_device_batch,
            sampler=OrdreReprenable(len(train_ds)),
            collate_fn=coll,
        )
        val_loader = DataLoader(
            val_ds, batch_size=args.per_device_batch, shuffle=False, collate_fn=coll
        )
        device = torch.device("cpu" if args.dry_run or not torch.cuda.is_available() else "cuda")
        print(f"Backend={backend_reel}, device={device}", flush=True)
        resultat = train_manual(model, tok, train_loader, val_loader, args, out, device)
    if backend_reel == "peft":
        recharger_meilleur(model, out / "adapter_best")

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
        "exemples": {
            "entrainement": len(train_ds),
            "entrainement_trop_longs": train_ds.trop_longs,
            "validation": len(val_ds),
            "validation_trop_longs": val_ds.trop_longs,
        },
        "resultat": resultat,
        "adaptateur": relatif(out / "adapter_best"),
        "fusion": relatif(merged),
        "gguf_q4_k_m": relatif(gguf),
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
