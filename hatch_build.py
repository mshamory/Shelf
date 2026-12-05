"""Records which commit a build of Shelf comes from, in shelf/_build.json, so the app can show
it (see src/shelf/version.py).

The commit comes from SHELF_BUILD_COMMIT, plus SHELF_BUILD_TAG for a release, when they're
set (the GitHub workflows and the Dockerfile set them). Otherwise it comes from git, when
building from a checkout, or from the _build.json an sdist already has. Editable installs
(uv sync, uv run) are skipped: those ask git each time Shelf starts."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


def _from_env() -> dict | None:
    commit = os.environ.get("SHELF_BUILD_COMMIT", "").strip()
    if not commit:
        return None
    tag = os.environ.get("SHELF_BUILD_TAG", "").strip()
    return {"commit": commit, "tags": [tag] if tag else [], "dirty": False}


def _from_git(root: Path) -> dict | None:
    if not (root / ".git").exists():
        return None

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              timeout=10, check=True).stdout.strip()

    try:
        return {"commit": git("rev-parse", "HEAD"),
                "tags": git("tag", "--points-at", "HEAD").split(),
                "dirty": bool(git("status", "--porcelain", "--untracked-files=no"))}
    except (OSError, subprocess.SubprocessError):
        return None


class BuildInfoHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict) -> None:
        if version == "editable":
            return
        root = Path(self.root)
        if (root / "src" / "shelf" / "_build.json").exists():
            return  # building the wheel from an sdist that already says
        info = _from_env() or _from_git(root) or {"commit": None, "tags": [], "dirty": False}
        self._tmp = tempfile.mkdtemp(prefix="shelf-build-")
        path = Path(self._tmp) / "_build.json"
        path.write_text(json.dumps(info))
        target = "shelf/_build.json" if self.target_name == "wheel" else "src/shelf/_build.json"
        build_data["force_include"][str(path)] = target

    def finalize(self, version: str, build_data: dict, artifact_path: str) -> None:
        if getattr(self, "_tmp", None):
            shutil.rmtree(self._tmp, ignore_errors=True)
