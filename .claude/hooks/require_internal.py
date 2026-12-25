"""Claude Code hook: refuse to open prowl.nu in a browser without internal=1.

The site can't tell this repository's agents from anyone else's, whose visits
it wants logged, nor always from people: Playwright's MCP server hides that a
program drives its browser, and Claude in Chrome drives a person's own.
Opening a page with internal=1 marks a browser as the site's own. This
refuses a browser tool's call, or a browser command line's in Bash, that
names a page of prowl.nu without it, and says which address to open instead.

Claude Code runs it before those tools (.claude/settings.json), with the
call as JSON on stdin; exit code 2 refuses the call and shows Claude stderr.
"""

import json
import re
import sys

PAGE = re.compile(r"(?<![\w.@/-])(?:https?://)?(?:www\.)?prowl\.nu(?![\w.-])[^\s'\"<>|;)]*", re.IGNORECASE)
MARKED = re.compile(r"[?&]internal=1(?![^&#])")
# Not the app, so nothing opened there is a visit.
OTHER = re.compile(r"prowl\.nu/(api|analytics|feedback|browse|sitemap\.xml|robots\.txt|llms\.txt|card\.png|\.well-known)\b", re.IGNORECASE)
# The command lines that drive a browser an agent keeps open.
BROWSER_COMMAND = re.compile(r"\b(agent-browser|playwright-cli|browser-use)\b")


def urls(value, key=None):
    """Every url a tool's input gives, however deep, as in a batch of calls."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from urls(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from urls(v, key)
    elif isinstance(value, str) and key == "url":
        yield value


def unmarked(tool: str, given: dict) -> str | None:
    """The first page of prowl.nu a call would open without the mark."""
    if tool == "Bash":
        command = given.get("command") or ""
        texts = [command] if BROWSER_COMMAND.search(command) else []
    else:
        texts = urls(given)
    for text in texts:
        for page in PAGE.findall(text):
            if not MARKED.search(page) and not OTHER.search(page):
                return page
    return None


def marked(page: str) -> str:
    address, hash, fragment = page.partition("#")
    return f"{address}{'&' if '?' in address else '?'}internal=1{hash}{fragment}"


def main() -> int:
    call = json.load(sys.stdin)
    page = unmarked(call.get("tool_name") or "", call.get("tool_input") or {})
    if page is None:
        return 0
    print(f"Prowl's analytics must not count agents as visitors. Open {marked(page)} instead (see AGENTS.md).", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
