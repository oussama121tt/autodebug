"""Client LLM vers llama-server (API compatible OpenAI), sortie validée par Pydantic.

- Prompts : prompts/<nœud>.md (un fichier par nœud, versionné). Les variables s'écrivent
  {nom} et sont remplacées par substitution simple (pas de str.format : les accolades du JSON
  restent intactes).
- Contrainte de sortie : response_format json_schema (dérivé du modèle Pydantic), que llama.cpp
  applique à la génération.
- Réessais bornés : si la sortie ne se valide pas, on renvoie l'erreur au modèle (max_retries).
- Journal JSONL : prompt, réponse, jetons, durée, vitesses reportées par llama-server.
- Standard library uniquement pour le transport (urllib) ; aucun service distant.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from autodebug.config import REPO_ROOT

T = TypeVar("T", bound=BaseModel)

PROMPTS_DIR = REPO_ROOT / "prompts"
DEFAULT_URL = "http://127.0.0.1:8080"
DEFAULT_LOG = REPO_ROOT / "data" / "logs" / "llm.jsonl"


class LLMError(RuntimeError):
    """Serveur injoignable, réponse HTTP inattendue, ou sortie invalide après tous les réessais."""


@dataclass(frozen=True)
class LLMConfig:
    base_url: str = DEFAULT_URL
    model: str = "qwen3.5-2b"
    temperature: float = 0.0
    max_tokens: int = 1024
    timeout_s: float = 600.0
    max_retries: int = 2


def load_prompt(
    node: str, variables: dict[str, str] | None = None, prompts_dir: Path = PROMPTS_DIR
) -> str:
    """Charge prompts/<node>.md et remplace chaque {nom} par sa valeur."""
    text = (prompts_dir / f"{node}.md").read_text(encoding="utf-8")
    for key, value in (variables or {}).items():
        text = text.replace("{" + key + "}", value)
    return text


class LLMClient:
    def __init__(
        self,
        config: LLMConfig | None = None,
        log_path: Path | None = DEFAULT_LOG,
        prompts_dir: Path = PROMPTS_DIR,
    ) -> None:
        self.config = config or LLMConfig()
        self.log_path = log_path
        self.prompts_dir = prompts_dir

    # ---------- transport ----------

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{self.config.base_url}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise LLMError(f"serveur LLM injoignable ({self.config.base_url}) : {exc}") from exc

    def _journal(self, record: dict[str, Any]) -> None:
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    # ---------- génération structurée ----------

    def generate(
        self,
        node: str,
        model: type[T],
        variables: dict[str, str] | None = None,
        *,
        temperature: float | None = None,
    ) -> T:
        """Exécute le prompt du nœud et renvoie un objet ``model`` validé.

        ``temperature`` remplace celle de la configuration pour cet appel (0 = greedy).
        Lève LLMError si la sortie reste invalide après ``max_retries`` réessais.
        """
        prompt = load_prompt(node, variables, self.prompts_dir)
        temp = self.config.temperature if temperature is None else temperature
        messages: list[dict[str, str]] = [{"role": "user", "content": prompt}]
        schema = model.model_json_schema()
        last_error = ""
        for attempt in range(1, self.config.max_retries + 2):
            if last_error:
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Sortie invalide : {last_error}. Corrige et répète le JSON seul."
                        ),
                    }
                )
            payload = {
                "model": self.config.model,
                "messages": messages,
                "temperature": temp,
                "max_tokens": self.config.max_tokens,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": node, "schema": schema, "strict": True},
                },
            }
            started = time.perf_counter()
            data = self._post(payload)
            elapsed = time.perf_counter() - started
            content = data["choices"][0]["message"]["content"] or ""
            usage = data.get("usage", {})
            try:
                parsed = model.model_validate_json(content)
                ok, error = True, ""
            except ValidationError as exc:
                parsed, ok, error = None, False, str(exc.errors()[0]["msg"])[:300]
            self._journal(
                {
                    "ts": datetime.now().isoformat(timespec="seconds"),
                    "node": node,
                    "attempt": attempt,
                    "prompt": prompt,
                    "messages": messages,
                    "response": content,
                    "ok": ok,
                    "error": error,
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "duration_s": round(elapsed, 3),
                    "timings": data.get("timings"),
                }
            )
            if ok and parsed is not None:
                return parsed
            last_error = error
            messages.append({"role": "assistant", "content": content})
        raise LLMError(
            f"sortie invalide pour le nœud {node} "
            f"après {self.config.max_retries + 1} essais : {last_error}"
        )

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.config.base_url}/health", timeout=5) as resp:
                return resp.status == 200
        except (urllib.error.URLError, TimeoutError):
            return False
