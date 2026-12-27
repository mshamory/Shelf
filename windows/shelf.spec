# PyInstaller: Shelf.exe and its own Python in dist/Shelf/ (see build.ps1).
from importlib.metadata import distributions
from importlib.util import find_spec
from pathlib import Path

from PIL import Image
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

import shelf

icon = Path(workpath) / "shelf.ico"
icon.parent.mkdir(parents=True, exist_ok=True)
Image.open(Path(shelf.__file__).parent / "static" / "icons" / "icon-512.png").save(
    icon, sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])

# Templates, styles, scripts, the browser extensions and _build.json (the version shown).
datas = collect_data_files("shelf")
for name in ("trafilatura", "courlan", "htmldate", "dateparser", "dateparser_data", "tld",
             "tzdata", "certifi"):
    if find_spec(name):
        datas += collect_data_files(name)
# Every package's metadata, which has its license.
build_only = {"altgraph", "pefile", "pyinstaller", "pyinstaller-hooks-contrib", "pywin32-ctypes",
              "setuptools"}
for name in sorted({d.metadata["Name"].lower() for d in distributions()} - build_only):
    datas += copy_metadata(name)

# Loaded by name while running, so PyInstaller can't see them.
hidden = collect_submodules("shelf") + collect_submodules("uvicorn") + ["pystray._win32"]
if find_spec("dateparser"):
    hidden += collect_submodules("dateparser.data")

a = Analysis(["shelf_app.py"], datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "pytest", "IPython"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Shelf", icon=str(icon), console=False,
          upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Shelf", upx=False)
