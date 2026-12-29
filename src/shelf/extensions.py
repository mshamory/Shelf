"""The browser extensions, zipped: Shelf Capture for desktop browsers (extension/), and its
version for Firefox on Android (extension-android/), which uses the same scripts with its own
manifest and pages.

    python -m shelf.extensions android shelf-capture-android.zip
    python -m shelf.extensions info android    # its name, Firefox id and version

A release's container image and Windows app also bundle the add-ons signed for Firefox: the
release workflows put shelf-capture-<version>.xpi and shelf-capture-android-<version>.xpi in
addons/ (which git leaves out).
"""

import io
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
SOURCES = {"desktop": [HERE / "extension"], "android": [HERE / "extension", HERE / "extension-android"]}
NAMES = {"desktop": "shelf-capture", "android": "shelf-capture-android"}
# Android has no keyboard shortcuts or toolbar badge, the background script's only work.
LEFT_OUT = {"android": {"background.js"}}
ADDONS = HERE / "addons"
# Git on Windows can write the links in extension-android/ as small files holding the path.
LINK_TEXT = b"../extension/"


def _is_link_text(path: Path) -> bool:
    if path.stat().st_size > 100:
        return False
    return path.read_bytes().startswith(LINK_TEXT)


def files(kind: str) -> dict[str, Path]:
    """Each file's path in the extension, and where it is here. A later folder's file takes
    the place of an earlier one's (the Android manifest and pages)."""
    out: dict[str, Path] = {}
    for root in SOURCES[kind]:
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts \
                    and not _is_link_text(path):
                out[path.relative_to(root).as_posix()] = path
    for name in LEFT_OUT.get(kind, ()):
        out.pop(name, None)
    return dict(sorted(out.items()))


def zip_bytes(kind: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in files(kind).items():
            z.write(path, name)
    return buf.getvalue()


def manifest(kind: str) -> dict:
    return json.loads(files(kind)["manifest.json"].read_text(encoding="utf-8"))


def signed(kind: str) -> Path | None:
    """The add-on signed for Firefox, if this build has the one for this version."""
    path = ADDONS / f"{NAMES[kind]}-{manifest(kind)['version']}.xpi"
    return path if path.is_file() else None


if __name__ == "__main__":
    if sys.argv[1] == "info":
        kind = sys.argv[2]
        m = manifest(kind)
        print(NAMES[kind], m["browser_specific_settings"]["gecko"]["id"], m["version"])
    else:
        kind, out = sys.argv[1:3]
        Path(out).write_bytes(zip_bytes(kind))
