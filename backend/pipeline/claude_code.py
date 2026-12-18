"""One prompt through headless Claude Code (claude --print), answered to a JSON Schema.

pipeline.agy runs briefs through Antigravity's agents; this is the same call
for a Claude, so that a reading can be made by models of two families and
both are recorded alike. call() answers in the shape of agy's JSON output:

- status: "SUCCESS", "LIMIT" when the account's usage limit refused the
  call, or "ERROR".
- structured_output: the answer, as the schema shapes it.
- conversation_id: the session's id.
- usage: input_tokens (uncached, and not written to the cache),
  cache_write_tokens, cache_read_tokens, output_tokens (thinking included)
  and thinking_tokens.
- dollars: what the call would cost at list prices, as Claude Code reports
  it. On a subscription nothing is billed; it is the measure of use.
- quota and resets: percent of the five-hour and weekly limits remaining
  after the call, and when each window resets, under the names QUOTA gives
  them, as pipeline.agy.quota gives agy's. Claude Code reports them with
  each call rather than on request.

The call is made in an empty directory with no tools, no settings, no MCP
servers and a one-line system prompt in place of Claude Code's own, so the
model reads the prompt and nothing else: not a CLAUDE.md, a memory or the
machine's files. Prompt caching is off: Claude Code writes every prompt to
its cache, at twice the price of reading it once, and no two of a batch
run's prompts share enough to read it back (a 13,000-token prompt to Haiku
cost $0.0029 with the cache and $0.0016 without).

Usage: uv run python -m pipeline.claude_code PROMPT [--model M] [--effort E]
prints one call's answer, usage and quota, to check that the machine is signed in.
"""

import argparse
import datetime
import json
import os
import subprocess
import tempfile

SYSTEM = "You read what you are given and answer exactly as asked. Everything you need is in the message; there is nothing to look up."
QUOTA = {"five_hour": "Claude Code Five Hour Limit", "seven_day": "Claude Code Weekly Limit"}
FIVE_HOUR = QUOTA["five_hour"]


def harness() -> str:
    out = subprocess.run(["claude", "--version"], capture_output=True, text=True, check=False).stdout.split()
    return f"claude-code {out[0] if out else ''}".strip()


def call(prompt: str, schema: dict, model: str, effort: str = "medium", timeout: int = 900) -> dict:
    """One call; see the module docstring for what it answers."""
    with tempfile.TemporaryDirectory(prefix="claude-") as cwd:
        try:
            p = subprocess.run(
                ["claude", "--print", "--model", model, "--effort", effort, "--system-prompt", SYSTEM, "--tools", "", "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--output-format", "stream-json", "--verbose", "--json-schema", json.dumps(schema)],
                input=prompt,
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout,
                env={**os.environ, "DISABLE_PROMPT_CACHING": "1"},
            )
        except subprocess.TimeoutExpired:
            return {"status": "ERROR", "error": f"no answer in {timeout} seconds", "usage": {}}
    result, quota, resets, refused = None, {}, {}, False
    for line in p.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "result":
            result = event
        elif event.get("type") == "rate_limit_event":
            info = event.get("rate_limit_info", {})
            refused = refused or info.get("status") == "rejected"
            for window, name in QUOTA.items():
                if (w := info.get("unifiedWindows", {}).get(window)) and w.get("utilization") is not None:
                    quota[name] = round(100 * (1 - w["utilization"]))
                    if w.get("resetsAt"):
                        resets[name] = datetime.datetime.fromtimestamp(w["resetsAt"], datetime.UTC).isoformat(timespec="seconds")
    if result is None:
        return {"status": "LIMIT" if refused else "ERROR", "error": (p.stderr or p.stdout)[-500:], "usage": {}, "quota": quota, "resets": resets}
    u = result.get("usage", {})
    failed = result.get("is_error") or result.get("structured_output") is None
    return {
        "status": "LIMIT" if failed and refused else "ERROR" if failed else "SUCCESS",
        "error": str(result.get("result"))[:500] if failed else None,
        "structured_output": result.get("structured_output"),
        "conversation_id": result.get("session_id"),
        "usage": {
            "input_tokens": u.get("input_tokens", 0),
            "cache_write_tokens": u.get("cache_creation_input_tokens", 0),
            "cache_read_tokens": u.get("cache_read_input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0),
            "thinking_tokens": (u.get("output_tokens_details") or {}).get("thinking_tokens", 0),
        },
        "dollars": result.get("total_cost_usd", 0.0),
        "quota": quota,
        "resets": resets,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("prompt")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", default="low")
    args = parser.parse_args()
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
    print(json.dumps({"harness": harness()} | call(args.prompt, schema, args.model, args.effort), indent=1))


if __name__ == "__main__":
    main()
