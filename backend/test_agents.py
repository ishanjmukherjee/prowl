"""Checks that agents are told from visitors, and the site's own from others'.

Usage: uv run --with pytest pytest test_agents.py

What the page itself marks is checked in frontend/src/telemetry.test.ts.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import querylog
import visitors

ROOT = Path(__file__).resolve().parents[1]
CHROME = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"


HEADLESS = CHROME.replace("Chrome/", "HeadlessChrome/")


@pytest.mark.parametrize(
    "agent, driven, device",
    [
        ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot", None, "agent"),
        ("Claude-User (claude-code/2.1.0; +https://support.anthropic.com/)", None, "agent"),
        ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)", None, "agent"),
        (CHROME + " (compatible; Claude-Agent/1.0)", None, "agent"),
        (CHROME.replace("Chrome/", "Cursor/2.1.0 Chrome/").replace(" Safari", " Electron/37.0.0 Safari"), None, "agent"),
        (CHROME, True, "agent"),
        (HEADLESS, True, "agent"),
        (HEADLESS, None, "bot"),
        ("Mozilla/5.0 (compatible; ClaudeBot/1.0; +claudebot@anthropic.com)", None, "bot"),
        ("Mozilla/5.0 (compatible; Googlebot/2.1)", True, "bot"),
        ("curl/8.5.0", None, "bot"),
        (None, True, "bot"),
    ],
)
def test_agents_are_told_from_bots(agent, driven, device):
    assert querylog.device(agent, driven) == device


def test_agents_searches_are_logged():
    log = querylog.QueryLog.__new__(querylog.QueryLog)
    log.thread, log.sha, log.queue, log.whole = object(), None, querylog.queue.Queue(10), querylog.OrderedDict()

    def logged(agent, cause, sent="auto=1"):
        log.put("abcdefgh12345678", "search", False, agent, {"q": "coral", "cause": cause}, visitors.request({"x-client": sent}, None, None))
        if log.queue.empty():
            return None
        (_, _, _, internal, data, _), _ = log.queue.get_nowait()
        return internal, json.loads(data)["device"]

    assert logged(CHROME, "load") == logged(CHROME, "type") == logged(HEADLESS, "type") == (False, "agent")
    assert logged("Claude-User (claude-code/2.1.0)", None, "") == (False, "agent")
    assert logged(HEADLESS, "load") is None  # what a crawler does, by the hundred thousand


@pytest.mark.parametrize(
    "agent, device",
    [
        (CHROME, "desktop"),
        (CHROME + " Edg/143.0.0.0", "desktop"),
        ("Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Gecko/20100101 Firefox/146.0", "desktop"),
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1", "mobile"),
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 360.0.0.30.109", "mobile"),
        ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/28.0 Chrome/130.0.0.0 Mobile Safari/537.36", "mobile"),
        ("Opera/9.80 (Android; Opera Mini/36.2/191.256; U; en) Presto/2.12.423 Version/12.16 Mobile", "mobile"),
    ],
)
def test_peoples_browsers_are_not(agent, device):
    assert querylog.device(agent) == device


def hook(tool: str, **given) -> tuple[int, str]:
    ran = subprocess.run(
        [sys.executable, str(ROOT / ".claude/hooks/require_internal.py")],
        input=json.dumps({"tool_name": tool, "tool_input": given}),
        capture_output=True,
        text=True,
    )
    return ran.returncode, ran.stderr


@pytest.mark.parametrize(
    "tool, given, instead",
    [
        ("mcp__playwright__browser_navigate", {"url": "https://prowl.nu"}, "https://prowl.nu?internal=1"),
        ("mcp__claude-in-chrome__navigate", {"url": "prowl.nu/?q=coral#top", "tabId": 1}, "prowl.nu/?q=coral&internal=1#top"),
        ("mcp__claude-in-chrome__browser_batch", {"actions": [{"name": "navigate", "input": {"url": "https://www.prowl.nu/p/12"}}]}, "https://www.prowl.nu/p/12?internal=1"),
        ("mcp__chrome-devtools__new_page", {"url": "https://prowl.nu/?internal=0"}, "https://prowl.nu/?internal=0&internal=1"),
        ("Bash", {"command": "agent-browser open 'https://prowl.nu/p/12' && agent-browser snapshot"}, "https://prowl.nu/p/12?internal=1"),
    ],
)
def test_the_hook_refuses_an_unmarked_page(tool, given, instead):
    code, said = hook(tool, **given)
    assert code == 2 and f"Open {instead} instead" in said


@pytest.mark.parametrize(
    "tool, given",
    [
        ("mcp__playwright__browser_navigate", {"url": "https://prowl.nu/?q=coral&internal=1"}),
        ("mcp__playwright__browser_navigate", {"url": "https://prowl.nu/analytics"}),
        ("mcp__playwright__browser_navigate", {"url": "http://localhost:5173/"}),
        ("mcp__playwright__browser_navigate", {"url": "https://example.com/prowl.nu"}),
        ("mcp__playwright__browser_type", {"text": "https://prowl.nu"}),
        ("Bash", {"command": "curl https://prowl.nu/api/search?q=coral"}),
        ("Bash", {}),
    ],
)
def test_the_hook_leaves_the_rest_alone(tool, given):
    assert hook(tool, **given) == (0, "")


def test_the_hook_runs_before_the_tools_that_open_pages():
    [entry] = json.loads((ROOT / ".claude/settings.json").read_text())["hooks"]["PreToolUse"]
    for tool in (
        "Bash",
        "mcp__claude-in-chrome__navigate",
        "mcp__Claude_Browser__navigate",
        "mcp__playwright__browser_navigate",
        "mcp__plugin_playwright_playwright__browser_navigate",
        "mcp__chrome-devtools__new_page",
        "mcp__puppeteer__puppeteer_navigate",
    ):
        assert re.fullmatch(entry["matcher"], tool), tool
    assert not re.fullmatch(entry["matcher"], "mcp__github__get_me")
