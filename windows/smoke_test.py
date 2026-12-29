"""Installs, uses, updates and uninstalls Shelf, as a check of the finished installer:

    python windows/smoke_test.py dist/Shelf-Setup-0.4.0.exe

It really installs it, for the current Windows user, so it only runs on a CI machine."""

import ctypes
import http.client
import io
import json
import os
import subprocess
import sys
import time
import winreg
import zipfile
from ctypes import wintypes
from pathlib import Path

LOCAL = Path(os.environ["LOCALAPPDATA"])
APP = LOCAL / "Programs" / "Shelf"
EXE = APP / "Shelf.exe"
DATA = LOCAL / "Shelf"
LIBRARY = Path(os.environ["USERPROFILE"]) / "Shelf Library"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
QUIET = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


def request(method, path, body=None, **headers):
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=30)
    try:
        if body is not None:
            body, headers["Content-Type"] = json.dumps(body), "application/json"
        conn.request(method, path, body, headers)
        r = conn.getresponse()
        return r.status, r.read()
    finally:
        conn.close()


def start():
    began = time.monotonic()
    process = subprocess.Popen([EXE, "--background"])
    while time.monotonic() - began < 90:
        try:
            status, body = request("GET", "/healthz")
            if status == 200:
                print(f"started in {time.monotonic() - began:.1f}s: {json.loads(body)}")
                return process
        except OSError:
            pass
        assert process.poll() is None, f"Shelf.exe ended with {process.returncode}"
        time.sleep(0.3)
    raise AssertionError("Shelf didn't answer")


def sign_in_entry():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, "Shelf")[0]
    except OSError:
        return None


def answer(button_ids):
    """Press these buttons, one in each dialog the uninstaller shows."""
    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.IsWindow.argtypes = user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetClassNameW.argtypes = user32.GetWindowTextW.argtypes = [
        wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    def windows():
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def note(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                kind, title = ctypes.create_unicode_buffer(99), ctypes.create_unicode_buffer(99)
                user32.GetClassNameW(hwnd, kind, 99)
                user32.GetWindowTextW(hwnd, title, 99)
                found.append((hwnd, kind.value, title.value))
            return True

        user32.EnumWindows(note, 0)
        return found

    def dialog():
        return next((hwnd for hwnd, kind, title in windows()
                     if kind == "#32770" and "Uninstall" in title), None)

    for number, button in enumerate(button_ids, 1):
        deadline = time.monotonic() + 45
        while not (hwnd := dialog()):
            assert time.monotonic() < deadline, f"dialog {number} didn't open: {windows()}"
            time.sleep(0.2)
        time.sleep(0.5)
        user32.PostMessageW(hwnd, 0x0400 + 102, button, 0)  # TDM_CLICK_BUTTON, a task dialog
        user32.PostMessageW(hwnd, 0x0111, button, 0)  # WM_COMMAND, a message box
        while user32.IsWindow(hwnd):
            assert time.monotonic() < deadline, f"dialog {number} didn't close: {windows()}"
            time.sleep(0.1)


def uninstall(*args, buttons=()):
    subprocess.Popen([APP / "unins000.exe", *args])
    answer(buttons)
    deadline = time.monotonic() + 60  # it carries on from a copy of itself
    while (APP / "unins000.exe").exists() or EXE.exists() or sign_in_entry():
        assert time.monotonic() < deadline, "it wasn't removed"
        time.sleep(0.3)
    time.sleep(2)  # the data, if chosen, goes last


def main(setup: Path) -> None:
    print("1. Install, with starting at sign-in chosen")
    subprocess.run([setup, *QUIET, "/TASKS=startup"], check=True, timeout=180)
    assert EXE.is_file() and str(EXE) in sign_in_entry()

    print("2. Use it")
    process = start()
    status, body = request("POST", "/api/novels", {"title": "Night Train"})
    assert status == 201, body
    novel = json.loads(body)["novel"]["id"]
    text = "<p>" + "The train rattled on through the endless night. " * 12 + "</p>"
    status, body = request("POST", f"/api/novels/{novel}/chapters", {
        "url": "https://example.com/night-train/chapter-1/",
        "html": "<html><head><title>Chapter 1: Departure</title></head><body><main><article>"
                f"<h1>Chapter 1: Departure</h1>{text * 4}</article></main></body></html>"})
    assert status in (200, 201), body
    assert b"Night Train" in request("GET", "/")[1]
    status, page = request("GET", f"/novel/{novel}")
    assert status == 200 and b"Departure" in page
    for kind in ("extension", "extension-android"):
        status, data = request("GET", f"/{kind}.zip")
        assert status == 200 and "popup.js" in zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert request("GET", "/static/shelf.css")[0] == 200
    status, _ = request("POST", "/api/novels", {"title": "x"}, Origin="https://other.example")
    assert status == 403, "a form from another website got through"
    assert LIBRARY.is_dir() and (DATA / "data" / "shelf.db").is_file()
    log = (DATA / "shelf.log").read_text(encoding="utf-8")
    assert "Traceback" not in log, log

    print("3. A second copy steps aside")
    assert subprocess.run([EXE, "--background"], timeout=60).returncode == 0
    assert process.poll() is None

    print("4. Update while it's running")
    # As an update from another version would: the database is copied first.
    options = json.loads((DATA / "desktop.json").read_text(encoding="utf-8"))
    subprocess.run([setup, *QUIET], check=True, timeout=180)
    assert process.wait(10) == 0, "the installer didn't stop Shelf properly"
    assert str(EXE) in sign_in_entry()
    options["last_version"] = "0.0.1"
    (DATA / "desktop.json").write_text(json.dumps(options), encoding="utf-8")
    process = start()
    assert b"Departure" in request("GET", f"/novel/{novel}")[1], "the novel is gone"
    assert (DATA / "backups" / "shelf-before-update-from-0.0.1.db").is_file()

    print("5. Quit")
    assert subprocess.run([EXE, "--quit"], timeout=60).returncode == 0
    assert process.wait(10) == 0

    print("   The phone's window opens and closes")
    options["phone_password"] = "abcd-efgh-jkmn"
    (DATA / "desktop.json").write_text(json.dumps(options), encoding="utf-8")
    window = subprocess.Popen([EXE, "--phone-window"])
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype = wintypes.HWND
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    deadline = time.monotonic() + 30
    while not (hwnd := user32.FindWindowW(None, "Shelf on your phone")):
        assert window.poll() is None and time.monotonic() < deadline, "no window"
        time.sleep(0.2)
    time.sleep(1)
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE, what the X sends
    assert window.wait(10) == 0

    print("6. Uninstall while it's running")
    process = start()
    uninstall(*QUIET)
    assert process.wait(10) == 0
    assert LIBRARY.is_dir() and (DATA / "data" / "shelf.db").is_file(), "the data is gone"
    (LIBRARY / "mine.epub").write_bytes(b"a book")

    yes, no, ok = 6, 7, 2  # a message box with just OK gives it the number of Cancel
    others = {p.name for p in LIBRARY.parent.iterdir()} - {LIBRARY.name}
    for name, args, buttons, kept in [
        ("keeping the data", [], [yes, yes, ok], True),
        ("changing your mind about deleting it", [], [yes, no, no, ok], True),
        ("deleting it", [], [yes, no, yes, ok], False),
        ("deleting it silently", [*QUIET, "/DELETEDATA"], [], False),
    ]:
        print(f"7. Uninstall, {name}")
        subprocess.run([setup, *QUIET], check=True, timeout=180)
        if not LIBRARY.exists():
            start()
        uninstall(*args, buttons=buttons)
        if kept:
            assert (LIBRARY / "mine.epub").is_file() and (DATA / "data" / "shelf.db").is_file()
        else:
            assert not LIBRARY.exists() and not DATA.exists(), "the data is still there"
    assert others <= {p.name for p in LIBRARY.parent.iterdir()}, "it deleted something else"
    print("All good")


if __name__ == "__main__":
    if not os.environ.get("CI"):
        sys.exit("This installs and removes Shelf for real; it only runs on CI.")
    try:
        main(Path(sys.argv[1]).resolve())
    except BaseException:
        if (DATA / "shelf.log").exists():
            print((DATA / "shelf.log").read_text(encoding="utf-8"), file=sys.stderr)
        raise
