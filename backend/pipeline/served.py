"""One prompt to an open-weights model served behind an OpenAI-compatible API, answered to a JSON Schema.

pipeline.agy and pipeline.claude_code read through subscriptions, whose
limits a large reading runs into; this reads through a model served with
vLLM on a machine of one's own, which has none. call() answers in the shape
of agy's JSON output: status ("SUCCESS" or "ERROR"), structured_output,
conversation_id (the completion's id) and usage (input_tokens, output_tokens
with thinking included, and thinking_tokens where the server counts them).

Where the server is, is not in the repository:

- SERVED_URL: the API's base, by default http://127.0.0.1:8811/v1, which is
  where an SSH tunnel to the serving node ends.
- SERVED_KEY, or the file ~/.prowl_served_key: the key the server was
  started with.

effort is the model's own name for how long it reasons before it answers
("low", "high" or "xhigh" for Qwen4), or "none" for not at all. The answer
is held to the schema by the server (guided decoding), after the reasoning.
Sampling is left to the defaults the model ships with.

Usage: uv run python -m pipeline.served PROMPT --model M [--effort high]
prints one call's answer and usage, to check that the server answers.
"""

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

SYSTEM = "You read what you are given and answer exactly as asked, with the JSON object the message describes and nothing else. Everything you need is in the message; there is nothing to look up."
URL = "http://127.0.0.1:8811/v1"
KEY_FILE = Path.home() / ".prowl_served_key"
# Enough for the reasoning over a batch and its answer.
MAX_TOKENS = 12000


def base() -> str:
    return os.environ.get("SERVED_URL", URL).rstrip("/")


def key() -> str:
    return os.environ.get("SERVED_KEY") or (KEY_FILE.read_text().strip() if KEY_FILE.exists() else "")


def request(path: str, body: dict | None = None, timeout: int = 900) -> dict:
    """path under the API's base, or from the server's root if it starts with two slashes."""
    url = base().removesuffix("/v1") + path[1:] if path.startswith("//") else base() + path
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key()}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def harness() -> str:
    """The server and its version, as the ledger names it."""
    try:
        version = request("//version", timeout=20).get("version", "")
    except (OSError, ValueError):
        version = ""
    return f"vllm {version}".strip()


def call(prompt: str, schema: dict, model: str, effort: str = "high", timeout: int = 900) -> dict:
    """One call; see the module docstring for what it answers."""
    body = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}},
        "reasoning_effort": effort,
        "max_tokens": MAX_TOKENS,
    }
    try:
        r = request("/chat/completions", body, timeout)
    except urllib.error.HTTPError as e:
        return {"status": "ERROR", "error": f"HTTP {e.code}: {e.read().decode(errors='replace')[-400:]}", "usage": {}}
    except (OSError, ValueError) as e:
        return {"status": "ERROR", "error": f"{type(e).__name__}: {e}"[-400:], "usage": {}}
    u = r.get("usage") or {}
    usage = {
        "input_tokens": u.get("prompt_tokens", 0),
        "output_tokens": u.get("completion_tokens", 0),
        "thinking_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0),
    }
    choice = (r.get("choices") or [{}])[0]
    out = {"conversation_id": r.get("id"), "usage": usage, "dollars": 0.0}
    try:
        answer = json.loads(choice.get("message", {}).get("content") or "")
    except ValueError:
        return {**out, "status": "ERROR", "error": f"no JSON in the answer (finish_reason {choice.get('finish_reason')})"}
    return {**out, "status": "SUCCESS", "structured_output": answer}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("prompt")
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", default="high")
    args = parser.parse_args()
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
    print(harness())
    print(json.dumps(call(args.prompt, schema, args.model, args.effort), indent=2))


if __name__ == "__main__":
    main()
