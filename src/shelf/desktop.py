"""Shelf as a Windows app: runs the server on this computer, opens it in the browser and
stays in the notification area (the "tray"). windows/ turns this into Shelf.exe.

    Shelf.exe               start Shelf and open it; if it's running, just open it
    Shelf.exe --background  start without opening the browser (when you sign in to Windows)
    Shelf.exe --quit        stop the running Shelf and wait until it has (the installer)
    Shelf.exe --phone-window, --port-window  show an address (Shelf starts these itself)

Everything but the library is in %LOCALAPPDATA%\\Shelf: the database (data/), its copies from
before updates (backups/), shelf.log, desktop.json (what the tray menu changes) and, for
settings the menu doesn't have, a .env file with the SHELF_ variables in guide/installing.md."""

from __future__ import annotations

import argparse
import contextlib
import http.client
import json
import logging
import logging.handlers
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import __version__

log = logging.getLogger("shelf.desktop")

DEFAULT_PORT = 8000  # where the browser extension looks for Shelf
LOCAL_NAMES = "localhost,127.0.0.1,[::1]"
RELEASES_API = "https://api.github.com/repos/mshamory/Shelf/releases/latest"
RELEASES_PAGE = "https://github.com/mshamory/Shelf/releases/latest"
UPDATE_CHECK_EVERY = 24 * 3600
BACKUPS_KEPT = 3
START_TIMEOUT = 120  # the first start after an update can have a database to convert
# Names other copies of Shelf.exe, for the same Windows user, know this one by.
MUTEX = "Local\\ShelfDesktopRunning"
QUIT_EVENT = "Local\\ShelfDesktopQuit"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Shelf"


def default_library() -> Path:
    """Not in Documents: OneDrive often syncs that, and can leave files online only."""
    return Path(os.environ.get("USERPROFILE") or Path.home()) / "Shelf Library"


# -- what the tray menu changes ------------------------------------------------------------


@dataclass
class Options:
    port: int = DEFAULT_PORT
    phone: bool = False  # let other devices on the network connect
    phone_password: str = ""
    check_updates: bool = True
    last_version: str = ""  # the version that last ran, to copy the database before an update

    @classmethod
    def load(cls, path: Path) -> Options:
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError):
            log.warning("Couldn't read %s: using the defaults", path)
            return cls()
        options = cls()
        for f in fields(cls):
            value = saved.get(f.name) if isinstance(saved, dict) else None
            if type(value) is type(getattr(options, f.name)):
                setattr(options, f.name, value)
        if not 0 < options.port < 65536:
            options.port = DEFAULT_PORT
        return options

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".tmp")
        new.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        new.replace(path)


def prepare_environment(folder: Path) -> None:
    """Shelf's folders, before shelf.config reads them. Variables that are already set, in
    Windows or in the .env file, win."""
    from dotenv import dotenv_values

    folder.mkdir(parents=True, exist_ok=True)
    os.chdir(folder)  # shelf.config reads .env from the current folder
    given = {k.upper() for k in (*os.environ, *dotenv_values(folder / ".env"))}
    for name, value in {"SHELF_DATA_DIR": folder / "data",
                        "SHELF_LIBRARY_DIR": default_library()}.items():
        if name not in given:
            os.environ[name] = str(value)


def new_password() -> str:
    """Easy to type on a phone: no letters or digits that look alike."""
    letters = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3))


# -- the database's copies -----------------------------------------------------------------


def back_up(database: Path, folder: Path, version: str) -> Path | None:
    """Copy the database before a new version changes it: there's no way to change it back."""
    if not database.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w.+-]", "_", version or "unknown")
    target = folder / f"shelf-before-update-from-{name}.db"
    partial = target.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    with contextlib.closing(sqlite3.connect(database)) as src, \
            contextlib.closing(sqlite3.connect(partial)) as dst:
        src.backup(dst)
    partial.replace(target)
    # Never this copy, even if the clock was turned back since the others were made.
    others = sorted((p for p in folder.glob("shelf-before-update-from-*.db") if p != target),
                    key=lambda p: p.stat().st_mtime, reverse=True)
    for old in others[BACKUPS_KEPT - 1:]:
        old.unlink(missing_ok=True)
    return target


# -- the network ---------------------------------------------------------------------------


def port_is_free(port: int, host: str = "127.0.0.1") -> bool:
    # Windows lets a program listen on 127.0.0.1 while another has the port on every
    # address, so also see whether anything answers.
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with contextlib.suppress(OSError), socket.socket(family, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex((address, port)) == 0:
                return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def choose_port(preferred: int, host: str = "127.0.0.1") -> int:
    for port in (preferred, *range(DEFAULT_PORT, DEFAULT_PORT + 50)):
        if port_is_free(port, host):
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def network_address() -> str | None:
    """This computer's address on the home network. Nothing is sent: connecting a UDP
    socket only picks the network card."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            address = s.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") or address == "0.0.0.0" else address


def is_answering(port: int) -> bool:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", "/healthz")
        reply = conn.getresponse()
        return reply.status == 200 and json.loads(reply.read()).get("ok") is True
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        conn.close()


# -- updates -------------------------------------------------------------------------------


def version_key(version: str) -> tuple[int, ...]:
    m = re.match(r"v?(\d+(?:\.\d+)*)", version)
    return tuple(int(n) for n in m.group(1).split(".")) if m else ()


def newer_release(release: dict, current: str = __version__) -> str | None:
    """The release's version, if it's newer than this one and has an installer."""
    tag = str(release.get("tag_name") or "")
    installer = any(str(a.get("name", "")).lower().startswith("shelf-setup")
                    for a in release.get("assets") or [])
    return tag.removeprefix("v") if installer and version_key(tag) > version_key(current) else None


def look_for_update() -> str | None:
    import httpx

    try:
        r = httpx.get(RELEASES_API, timeout=15, follow_redirects=True,
                      headers={"User-Agent": "Shelf", "Accept": "application/vnd.github+json"})
        r.raise_for_status()
        return newer_release(r.json())
    except (httpx.HTTPError, ValueError, AttributeError) as e:
        log.info("Couldn't look for a new version: %s", e)
        return None


# -- Windows -------------------------------------------------------------------------------


def _kernel32():
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k.CreateMutexW.restype = wintypes.HANDLE
    k.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k.OpenMutexW.restype = wintypes.HANDLE
    k.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k.CreateEventW.restype = wintypes.HANDLE
    k.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k.OpenEventW.restype = wintypes.HANDLE
    k.SetEvent.argtypes = [wintypes.HANDLE]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.WaitForSingleObject.restype = wintypes.DWORD
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


class OnlyCopy:
    """Held by the running Shelf until it ends, and how others ask it to quit."""

    def __init__(self, mutex: str = MUTEX, event: str = QUIT_EVENT):
        import ctypes

        self._k = _kernel32()
        self._event = None
        self._mutex = self._k.CreateMutexW(None, False, mutex)
        self.first = bool(self._mutex) and ctypes.get_last_error() != 183  # ALREADY_EXISTS
        if self.first:
            self._event = self._k.CreateEventW(None, True, False, event)

    def wait_for_quit(self) -> None:
        self._k.WaitForSingleObject(self._event, 0xFFFFFFFF)

    def close(self) -> None:
        for handle in (self._event, self._mutex):
            if handle:
                self._k.CloseHandle(handle)
        self._event = self._mutex = None


def is_running(mutex: str = MUTEX) -> bool:
    k = _kernel32()
    handle = k.OpenMutexW(0x00100000, False, mutex)  # SYNCHRONIZE
    if handle:
        k.CloseHandle(handle)
    return bool(handle)


def ask_to_quit(timeout: float = 30, mutex: str = MUTEX, event: str = QUIT_EVENT) -> bool:
    """Stop the running Shelf, if any. True once there is none."""
    k = _kernel32()
    deadline = time.monotonic() + timeout
    while is_running(mutex):
        if handle := k.OpenEventW(0x0002, False, event):  # EVENT_MODIFY_STATE
            k.SetEvent(handle)
            k.CloseHandle(handle)
        if time.monotonic() > deadline:
            return False
        time.sleep(0.2)
    return True


def show_message(text: str, error: bool = False) -> None:
    import ctypes

    # OK, an icon, and in front of other windows.
    ctypes.windll.user32.MessageBoxW(None, text, "Shelf", (0x10 if error else 0x40) | 0x10000)


def starts_at_sign_in() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, "Shelf")
            return True
    except OSError:
        return False


def set_start_at_sign_in(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, "Shelf", 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        else:
            with contextlib.suppress(FileNotFoundError):
                winreg.DeleteValue(key, "Shelf")


# -- the app -------------------------------------------------------------------------------


class App:
    def __init__(self, folder: Path, only_copy: OnlyCopy | None = None):
        self.folder = folder
        self.options_file = folder / "desktop.json"
        self.options = Options.load(self.options_file)
        self.only_copy = only_copy
        self.server = None
        self.thread: threading.Thread | None = None
        self.icon = None
        self.update: str | None = None
        self.port_changed = False
        self.failed = False
        self.window: subprocess.Popen | None = None
        self.done = threading.Event()
        self._own_password = None  # set by the user with SHELF_PASSWORD
        self._own_names = ""  # ...and SHELF_ALLOWED_HOSTS

    @property
    def url(self) -> str:
        return f"http://localhost:{self.options.port}/"

    def save(self) -> None:
        self.options.save(self.options_file)

    # The server

    def prepare(self) -> None:
        prepare_environment(self.folder)
        from .config import settings
        from .version import build_info

        self._own_password, self._own_names = settings.password, settings.allowed_hosts
        version = build_info()["version"]
        if self.options.last_version != version:
            back_up(settings.data_dir / "shelf.db", self.folder / "backups",
                    self.options.last_version)
            self.options.last_version = version
            self.save()

    def apply_access(self) -> str:
        """Who can connect: this computer only, or the network with a password. Returns the
        address to listen on."""
        from pydantic import SecretStr

        from .config import settings

        if not self.options.phone:
            settings.password = self._own_password
            settings.allowed_hosts = self._local_names()
            return "127.0.0.1"
        if not self._own_password and not self.options.phone_password:
            self.options.phone_password = new_password()
            self.save()
        settings.password = self._own_password or SecretStr(self.options.phone_password)
        # This computer's address can change; the sign-in keeps other websites out.
        settings.allowed_hosts = self._local_names() if self._own_names else ""
        return "0.0.0.0"

    def _local_names(self) -> str:
        """Always with this computer's own, which is_answering() uses."""
        return ",".join(filter(None, (self._own_names, LOCAL_NAMES)))

    def start_server(self) -> None:
        import uvicorn

        from .main import app

        host = self.apply_access()
        port = choose_port(self.options.port, host)
        if port != self.options.port:
            self.options.port = port
            self.port_changed = True
            self.save()
        log.info("Starting Shelf on %s, port %d", host, port)
        self.server = uvicorn.Server(uvicorn.Config(
            app, host=host, port=port, proxy_headers=False, log_config=None, access_log=False,
            timeout_graceful_shutdown=5))
        self.thread = threading.Thread(target=self._serve, args=(self.server,), daemon=True)
        self.thread.start()
        deadline = time.monotonic() + START_TIMEOUT
        while not (self.server.started and is_answering(port)):
            if not self.thread.is_alive() or time.monotonic() > deadline:
                self.stop_server()
                raise RuntimeError("The server didn't start")
            time.sleep(0.1)

    @staticmethod
    def _serve(server) -> None:
        try:
            server.run()
        except (Exception, SystemExit):  # uvicorn exits when it can't listen
            log.exception("The server stopped")

    def stop_server(self) -> None:
        if self.server is not None:
            self.server.should_exit = True
        if self.thread is not None:
            self.thread.join(15)
        self.server = self.thread = None

    # The tray menu

    def open(self, *_) -> None:
        webbrowser.open(self.url)

    def open_library(self, *_) -> None:
        from .config import settings

        os.startfile(settings.library_dir.resolve())

    def toggle_start_at_sign_in(self, *_) -> None:
        set_start_at_sign_in(not starts_at_sign_in())

    def show_window(self, which: str) -> None:
        """Open one of the windows below, in its own process, in place of the one before."""
        self.close_window()
        command = [sys.executable] if getattr(sys, "frozen", False) else \
            [sys.executable, "-m", "shelf.desktop"]
        self.window = subprocess.Popen([*command, f"--{which}-window"])

    def close_window(self) -> None:
        if self.window is not None and self.window.poll() is None:
            self.window.terminate()
            self.window.wait(5)

    def phone_window(self) -> dict:
        address = network_address()
        rows = [("Address", f"http://{address}:{self.options.port}")] if address else []
        if not self._own_password:
            rows.append(("Password", self.options.phone_password))
        return {
            "title": "Shelf on your phone", "rows": rows,
            "intro": "On your phone, on the same Wi-Fi, open this address in the browser."
                     if address else "This computer isn't on a network right now.",
            "note": ("The password is the one you set with SHELF_PASSWORD. "
                     if self._own_password else "")
                    + "If Windows asks, allow Shelf on private networks.\n\nShelf now asks for the "
                      "password on this computer too, and the browser extension needs it under "
                      "Settings."}

    def port_window(self) -> dict:
        return {
            "title": "Shelf has a new address", "rows": [("Address", self.url.rstrip("/"))],
            "intro": "Another program is using the address Shelf had, so Shelf moved.",
            "note": "If you use the browser extension, enter this address under its Settings."}

    def show_phone_window(self, *_) -> None:
        self.show_window("phone")

    def toggle_phone(self, *_) -> None:
        self.options.phone = not self.options.phone
        self.save()
        try:
            self.stop_server()
            self.start_server()
        except Exception:
            log.exception("Couldn't restart Shelf")
            self.failed = True  # run() says so, once the menu is gone
            self.quit()
            return
        if self.options.phone:
            self.show_phone_window()
        else:
            self.close_window()

    def open_download(self, *_) -> None:
        webbrowser.open(RELEASES_PAGE)

    def quit(self, *_) -> None:
        self.done.set()
        if self.icon is not None:
            self.icon.stop()

    def say_failed(self) -> None:
        show_message("Shelf couldn't start.\n\nWhat went wrong is at the end of this file:\n"
                     f"{self.folder / 'shelf.log'}", error=True)

    def make_icon(self):
        import pystray
        from PIL import Image

        item = pystray.MenuItem
        image = Image.open(Path(__file__).parent / "static" / "icons" / "icon-192.png")
        return pystray.Icon("Shelf", image, "Shelf", pystray.Menu(
            item("Open Shelf", self.open, default=True),
            item("Open library folder", self.open_library),
            pystray.Menu.SEPARATOR,
            item("Start when I sign in", self.toggle_start_at_sign_in,
                 checked=lambda _: starts_at_sign_in()),
            item("Let my phone connect", self.toggle_phone,
                 checked=lambda _: self.options.phone),
            item("Show the phone's address and password", self.show_phone_window,
                 visible=lambda _: self.options.phone),
            pystray.Menu.SEPARATOR,
            item(lambda _: f"Download version {self.update}", self.open_download,
                 visible=lambda _: self.update is not None),
            item("Quit", self.quit)))

    # Running

    def watch_for_quit(self) -> None:
        self.only_copy.wait_for_quit()
        log.info("Asked to quit")
        self.quit()

    def watch_for_updates(self) -> None:
        while not self.done.is_set():
            self.update = look_for_update()
            if self.update:
                self.icon.title = f"Shelf: version {self.update} is available"
                self.icon.update_menu()
                return
            self.done.wait(UPDATE_CHECK_EVERY)

    def icon_ready(self, icon) -> None:
        icon.visible = True
        if self.done.is_set():  # asked to quit before the icon was there
            icon.stop()
        elif self.options.check_updates:
            threading.Thread(target=self.watch_for_updates, daemon=True).start()

    def run(self, open_browser: bool = True) -> int:
        try:
            self.prepare()
            self.start_server()
        except Exception:
            log.exception("Couldn't start Shelf")
            self.stop_server()
            self.say_failed()
            return 1
        if self.only_copy is not None:
            threading.Thread(target=self.watch_for_quit, daemon=True).start()
        if open_browser:
            self.open()
            if self.port_changed:  # shown once: the new port is remembered
                self.show_window("port")
        try:
            self.icon = self.make_icon()
            self.icon.run(setup=self.icon_ready)
        except Exception:
            # No notification area (a remote session, say): keep serving until asked to quit.
            log.exception("Couldn't show Shelf's icon")
            self.done.wait()
        self.done.set()
        self.close_window()  # it would keep the installer from replacing files
        self.stop_server()
        log.info("Shelf has stopped")
        if self.failed:
            self.say_failed()
        return int(self.failed)


def set_up_logging(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        folder / "shelf.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # A windowed program has no console, and libraries that print would fail.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115


def open_running(folder: Path) -> int:
    """Shelf is already running, or just starting: open it in the browser."""
    deadline = time.monotonic() + START_TIMEOUT
    while is_running():
        port = Options.load(folder / "desktop.json").port
        if is_answering(port):
            webbrowser.open(f"http://localhost:{port}/")
            return 0
        if time.monotonic() > deadline:
            return 1
        time.sleep(0.3)
    return 1


def show_info_window(which: str) -> int:
    from .desktop_window import InfoWindow

    app = App(home())
    prepare_environment(app.folder)
    from .config import settings

    app._own_password = settings.password
    InfoWindow(**(app.phone_window() if which == "phone" else app.port_window())).show()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="Shelf")
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--quit", action="store_true")
    parser.add_argument("--phone-window", action="store_true")
    parser.add_argument("--port-window", action="store_true")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("This is Shelf's Windows app. Here, run: shelf", file=sys.stderr)
        return 2
    if args.quit:
        return 0 if ask_to_quit() else 1
    if args.phone_window or args.port_window:
        return show_info_window("phone" if args.phone_window else "port")
    folder = home()
    only_copy = OnlyCopy()
    if not only_copy.first:
        only_copy.close()  # or this one would keep the name taken
        return 0 if args.background else open_running(folder)
    # Never closed here: Windows does it when the process has ended, which is when the installer
    # can replace its files.
    set_up_logging(folder)
    return App(folder, only_copy).run(open_browser=not args.background)


if __name__ == "__main__":
    sys.exit(main())
