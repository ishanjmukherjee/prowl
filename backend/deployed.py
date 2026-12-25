"""Wait until prowl.nu serves a commit, and say so within seconds of it.

Asks the site's /api/health, which reports the commit it runs, every EVERY
seconds until that is the commit or a later one on its history: Railway may
skip a commit for the next one pushed. Every so often it also asks GitHub what
Railway says of the commit, so that a deployment that failed ends the wait and
is not waited out. A commit Railway does not deploy, because the push changed
none of its watch paths, is never served: the one before it is waited for
instead, which has all that the site uses of it.

Uses only the standard library, so it runs without uv.

Usage: python3 backend/deployed.py [COMMIT] [--timeout SECONDS]
COMMIT is anything git can read, by default the last pushed to main. Exits 0
once it is live, 1 if its deployment failed and 2 if the time ran out.
"""

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SITE = "https://prowl.nu"
API = "https://api.github.com/repos/ishanjmukherjee/prowl/commits"
EVERY = 2
EVERY_STATUS = 20  # GitHub answers 60 requests an hour without a sign-in


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=Path(__file__).parent)


def get(url: str):
    """The JSON at a URL, or None if it did not answer with any: a deploy can
    drop a request, and the next one asks again."""
    # Cloudflare refuses urllib's own User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": "prowl-deployed"})
    try:
        return json.load(urllib.request.urlopen(request, timeout=10))
    except (OSError, ValueError):
        return None


def serves(live: str | None, commit: str) -> bool:
    """Whether the live commit is this one or has it in its history."""
    if live is None or live == commit:
        return live == commit
    if git("cat-file", "-e", f"{live}^{{commit}}").returncode:
        git("fetch", "--quiet", "origin", "main")
    return git("merge-base", "--is-ancestor", commit, live).returncode == 0


def railway(commit: str) -> tuple[str, str]:
    """What Railway told GitHub of the web service at this commit, a state and
    a description, both empty when it has said nothing."""
    statuses = (get(f"{API}/{commit}/status") or {}).get("statuses", [])
    return next(((s["state"], s["description"] or "") for s in statuses if s["context"].endswith("- web")), ("", ""))


def awaited(commit: str) -> tuple[str, bool]:
    """The commit whose deployment brings this one's changes to the site, and
    whether that failed: this commit, or if Railway skipped it, the nearest
    before it that Railway deployed. Commits pushed together with a skipped
    one, of which Railway says nothing, were skipped with it."""
    state, description = railway(commit)
    skipped = description.startswith("No deployment needed")
    for _ in range(20):
        if not skipped or (state and not description.startswith("No deployment needed")):
            break
        commit = git("rev-parse", f"{commit}^").stdout.strip()
        state, description = railway(commit)
    return commit, state == "failure"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("commit", nargs="?", default="origin/main")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    found = git("rev-parse", "--verify", f"{args.commit}^{{commit}}")
    if found.returncode:
        parser.error(f"git has no commit {args.commit}")
    commit = found.stdout.strip()

    start, asked = time.monotonic(), float("-inf")
    while (waited := time.monotonic() - start) < args.timeout:
        live = (get(f"{SITE}/api/health") or {}).get("commit")
        if serves(live, commit):
            print(f"live after {waited:.0f} s: {SITE} serves {live[:7]}" + ("" if live == commit else f", which is after {commit[:7]}"))
            return 0
        if time.monotonic() - asked >= EVERY_STATUS:
            asked = time.monotonic()
            before, (commit, failed) = commit, awaited(commit)
            if commit != before:
                print(f"Railway does not deploy {before[:7]}, which changes nothing the site uses; waiting for {commit[:7]}")
                continue
            if failed:
                print(f"the deployment of {commit[:7]} failed after {waited:.0f} s; the site serves {(live or 'nothing')[:7]}")
                return 1
        time.sleep(EVERY)
    print(f"not live after {args.timeout} s: the site serves {(live or 'nothing')[:7]}, not {commit[:7]}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
