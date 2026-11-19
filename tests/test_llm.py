from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from autodebug.llm import LLMClient, LLMConfig, LLMError, load_prompt
from autodebug.schemas import RootCause


class ScriptedServer:
    """Faux llama-server : renvoie les contenus scénarisés, dans l'ordre."""

    def __init__(self, contents: list[str]) -> None:
        self.contents = list(contents)
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                outer.requests.append(json.loads(self.rfile.read(length)))
                content = outer.contents.pop(0) if outer.contents else "{}"
                body = json.dumps(
                    {
                        "choices": [{"message": {"content": content}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                        "timings": {"predicted_per_second": 4.2},
                    }
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:  # silence
                return

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> ScriptedServer:
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


VALID = json.dumps(
    {
        "cause": "division par zero",
        "file": "pkg/x.py",
        "symbol": "f",
        "line": 3,
        "evidence": [{"file": "pkg/x.py", "line": 3, "note": "b peut valoir 0"}],
    }
)


@pytest.fixture()
def prompts(tmp_path: Path) -> Path:
    (tmp_path / "explain.md").write_text("Issue : {issue}\nJSON seul.", encoding="utf-8")
    return tmp_path


def test_load_prompt_substitutes_variables_and_keeps_braces(prompts: Path) -> None:
    text = load_prompt("explain", {"issue": "bug"}, prompts)
    assert text == "Issue : bug\nJSON seul."
    (prompts / "x.md").write_text('{"a": 1} {issue}', encoding="utf-8")
    assert load_prompt("x", {"issue": "Y"}, prompts) == '{"a": 1} Y'


def test_valid_output_is_parsed_and_journaled(prompts: Path, tmp_path: Path) -> None:
    log = tmp_path / "llm.jsonl"
    with ScriptedServer([VALID]) as srv:
        client = LLMClient(
            LLMConfig(base_url=srv.url, max_retries=2), log_path=log, prompts_dir=prompts
        )
        result = client.generate("explain", RootCause, {"issue": "bug"})
    assert result.symbol == "f" and result.line == 3
    req = srv.requests[0]
    assert req["response_format"]["type"] == "json_schema"
    assert req["response_format"]["json_schema"]["strict"] is True
    assert req["temperature"] == 0.0
    record = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    assert record["ok"] is True and record["node"] == "explain" and record["attempt"] == 1
    assert record["prompt_tokens"] == 10 and record["completion_tokens"] == 5
    assert record["timings"]["predicted_per_second"] == 4.2


def test_invalid_output_is_retried_then_accepted(prompts: Path, tmp_path: Path) -> None:
    log = tmp_path / "llm.jsonl"
    with ScriptedServer(["pas du json", VALID]) as srv:
        client = LLMClient(
            LLMConfig(base_url=srv.url, max_retries=2), log_path=log, prompts_dir=prompts
        )
        result = client.generate("explain", RootCause, {"issue": "bug"})
    assert result.cause == "division par zero"
    assert len(srv.requests) == 2
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [r["ok"] for r in lines] == [False, True]
    assert lines[0]["error"]  # l'erreur de validation est journalisée


def test_gives_up_after_max_retries(prompts: Path, tmp_path: Path) -> None:
    with ScriptedServer(["x", "y", "z"]) as srv:
        client = LLMClient(
            LLMConfig(base_url=srv.url, max_retries=2),
            log_path=tmp_path / "l.jsonl",
            prompts_dir=prompts,
        )
        with pytest.raises(LLMError, match="après 3 essais"):
            client.generate("explain", RootCause, {"issue": "bug"})
    assert len(srv.requests) == 3


def test_unreachable_server_raises_llm_error(prompts: Path, tmp_path: Path) -> None:
    client = LLMClient(
        LLMConfig(base_url="http://127.0.0.1:9", timeout_s=2),
        log_path=tmp_path / "l.jsonl",
        prompts_dir=prompts,
    )
    assert client.health() is False
    with pytest.raises(LLMError, match="injoignable"):
        client.generate("explain", RootCause, {"issue": "bug"})
