"""Checks that coding agents' visits are told from visitors'.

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

ROOT = Path(__file__).resolve().parents[1]
CHROME = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"


@pytest.mark.parametrize(
    "agent",
    [
        None,
        "",
        "node",
        "axios/1.7.9",
        "undici",
        "Go-http-client/2.0",
        "Bun/1.3.0",
        "curl/8.5.0",
        "python-requests/2.32.3",
        "Claude-User (claude-code/2.1.0; +https://support.anthropic.com/)",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +Claude-User@anthropic.com)",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)",
        CHROME.replace("Chrome/", "HeadlessChrome/"),
        CHROME.replace(" Safari", " Safari (compatible; Claude-Agent/1.0)"),
        CHROME.replace("Chrome/", "Cursor/2.1.0 Chrome/").replace(" Safari", " Electron/37.0.0 Safari"),
        CHROME.replace("Chrome/", "Code/1.107.0 Chrome/").replace(" Safari", " Electron/37.0.0 Safari"),
    ],
)
def test_scripts_and_agents_are_bots(agent):
    assert querylog.device(agent) == "bot"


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
