"""Which version of Shelf this is, as shown in the footer, /healthz and the browser extension.

A release, built unchanged from its vX.Y.Z tag, shows just its number: "0.2.0". Anything
else adds the commit it was built from: "0.2.0+g359f7ea", with ".dirty" if it had
uncommitted changes, or "0.2.0+local" when the commit isn't known (a Docker image built
without SHELF_BUILD_COMMIT, for instance).

Built packages carry shelf/_build.json, written by hatch_build.py at the root of the repo.
Running from a git checkout asks git instead."""

from __future__ import annotations

import functools
import json
import subprocess
from pathlib import Path

from . import __version__

HERE = Path(__file__).resolve().parent
BUILD_FILE = HERE / "_build.json"


def git_state(root: Path) -> dict | None:
    """The checkout's commit, the tags on it and whether files have changed; None without
    git. (hatch_build.py has its own copy: it runs before this package is installed.)"""

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              timeout=5, check=True).stdout.strip()

    try:
        return {"commit": git("rev-parse", "HEAD"),
                "tags": git("tag", "--points-at", "HEAD").split(),
                "dirty": bool(git("status", "--porcelain", "--untracked-files=no"))}
    except (OSError, subprocess.SubprocessError):
        return None


def describe(commit: str | None, tags: list[str], dirty: bool, release: str = __version__) -> str:
    if not commit:
        return f"{release}+local"
    if f"v{release}" in tags and not dirty:
        return release
    return f"{release}+g{commit[:7]}" + (".dirty" if dirty else "")


@functools.cache
def build_info() -> dict:
    """{"version": what to show, "release": the version number, "commit": full hash or None}"""
    state: dict | None = None
    if BUILD_FILE.exists():
        try:
            state = json.loads(BUILD_FILE.read_text())
        except (OSError, ValueError):
            state = None
    elif (HERE.parents[1] / ".git").exists():  # src/shelf in a checkout
        state = git_state(HERE.parents[1])
    state = state if isinstance(state, dict) else {}
    commit = state.get("commit") or None
    return {"version": describe(commit, list(state.get("tags") or []), bool(state.get("dirty"))),
            "release": __version__, "commit": commit}
