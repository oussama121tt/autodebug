"""Compare, octet par octet, le format d'entraînement et le rendu de llama-server.

Aucune inférence (``/apply-template``, ``/tokenize``, ``/props``). Gabarit officiel :
``data/llm/hf/Qwen3.5-2B/chat_template.jinja``.

Usage : python -B -m training.check_gabarit [dossier du tokenizer]
        (llama-server sur 127.0.0.1:8080 ; sort avec 1 si un exemple diffère)
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "data/tools/llama-cpp-src/llama.cpp-b12599/gguf-py"))

from gguf import GGUFReader  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

from training.train_lora_2b import encoder_prompt  # noqa: E402

URL = "http://127.0.0.1:8080"


def norm(t: str) -> str:
    return t.replace("\r\n", "\n").rstrip("\n")


def sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:12]


def appel(chemin: str, corps: dict | None = None) -> dict:
    req = urllib.request.Request(
        URL + chemin,
        data=None if corps is None else json.dumps(corps).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


tok = AutoTokenizer.from_pretrained(
    sys.argv[1] if len(sys.argv) > 1 else str(root / "data/llm/hf/Qwen3.5-2B")
)
hf = (root / "data/llm/hf/Qwen3.5-2B/chat_template.jinja").read_text(encoding="utf-8")
gabarits = {"HF 2B chat_template.jinja": hf, "tokenizer utilisé": tok.chat_template}
for nom in ("Qwen3.5-2B-Q4_K_M.gguf", "Qwen3.5-9B-Q4_K_M.gguf"):
    champ = GGUFReader(root / "data/llm" / nom).fields["tokenizer.chat_template"]
    gabarits[nom] = bytes(champ.parts[champ.data[0]]).decode("utf-8")
props = appel("/props")
gabarits["serveur 8080 /props"] = props["chat_template"]
print("modèle servi :", Path(props["model_path"]).name)
for nom, g in gabarits.items():
    print(f"  {nom:28s} sha={sha(norm(g))} octets={len(norm(g).encode())}")

tok.chat_template = hf  # le gabarit officiel du 2B, celui du dossier d'entraînement
lignes = (root / "data/ft/t3_train.jsonl").read_text(encoding="utf-8").splitlines()
identiques = True
for i in (0, 1):
    ex = json.loads(lignes[i])
    messages = [{"role": "user", "content": ex["prompt"]}]
    local = tok.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    corps = {
        "messages": messages,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "reproduce", "schema": {"type": "object"}, "strict": True},
        },
    }
    serveur = appel("/apply-template", corps)["prompt"]
    ids_local = encoder_prompt(tok, ex["prompt"])
    ids_serveur = appel(
        "/tokenize", {"content": serveur, "add_special": True, "parse_special": True}
    )["tokens"]
    identiques &= local.encode() == serveur.encode() and ids_local == ids_serveur
    print(
        f"exemple {i} : texte identique={local.encode() == serveur.encode()} "
        f"({len(local.encode())} / {len(serveur.encode())} octets, "
        f"sha {sha(local)} / {sha(serveur)}) ; "
        f"tokens identiques={ids_local == ids_serveur} ({len(ids_local)} / {len(ids_serveur)})"
    )
    print("   fin locale  :", repr(local[-60:]))
    print("   fin serveur :", repr(serveur[-60:]))
    sans = appel("/apply-template", {"messages": messages})["prompt"]
    print("   témoin sans enable_thinking=False, fin :", repr(sans[-40:]))
    complet = tok.apply_chat_template(
        [*messages, {"role": "assistant", "content": ex["completion"]}],
        tokenize=False,
        enable_thinking=False,
    )
    appris = local + ex["completion"] + "<|im_end|>"
    print(
        "   prompt + réponse + <|im_end|> = début du gabarit complet :", complet.startswith(appris)
    )

sys.exit(0 if identiques else 1)
