"""The browser extensions, zipped: Shelf Capture for desktop browsers (extension/), and its
version for Firefox on Android (extension-android/), which uses the same scripts with its own
manifest and pages.

    python -m shelf.extensions android shelf-capture-android.zip
"""

import io
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
SOURCES = {"desktop": [HERE / "extension"], "android": [HERE / "extension", HERE / "extension-android"]}
NAMES = {"desktop": "shelf-capture", "android": "shelf-capture-android"}
# Android has no keyboard shortcuts or toolbar badge, the background script's only work.
LEFT_OUT = {"android": {"background.js"}}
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


if __name__ == "__main__":
    kind, out = sys.argv[1:3]
    Path(out).write_bytes(zip_bytes(kind))
