"""The Windows app (shelf/desktop.py), as far as it runs without a notification area. The
installer's own test is windows/smoke_test.py."""

import contextlib
import json
import socket
import sqlite3
import sys
import threading

import pytest
from pydantic import SecretStr

from shelf import desktop

from .test_app import client  # noqa: F401  (fixture)

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="uses the Windows API")


def test_options_are_kept_and_bad_ones_ignored(tmp_path):
    path = tmp_path / "Shelf" / "desktop.json"
    assert desktop.Options.load(path) == desktop.Options()
    desktop.Options(port=8003, phone=True, phone_password="pässword").save(path)
    assert desktop.Options.load(path) == desktop.Options(port=8003, phone=True,
                                                         phone_password="pässword")
    path.write_text(json.dumps({"port": "80", "phone": 1, "check_updates": False, "new": 1}))
    assert desktop.Options.load(path) == desktop.Options(check_updates=False)
    path.write_text('{"port": 99999}')
    assert desktop.Options.load(path).port == desktop.DEFAULT_PORT
    for broken in ("{", "[]"):
        path.write_text(broken)
        assert desktop.Options.load(path) == desktop.Options()


def test_folders_unless_the_user_chose_them(tmp_path, monkeypatch):
    import os

    folder = tmp_path / "Shelf"
    monkeypatch.chdir(tmp_path)  # put back afterwards
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "me"))
    for name in ("SHELF_DATA_DIR", "SHELF_LIBRARY_DIR"):
        monkeypatch.setenv(name, "")  # so monkeypatch puts them back...
        monkeypatch.delenv(name)
    desktop.prepare_environment(folder)
    assert os.environ["SHELF_DATA_DIR"] == str(folder / "data")
    assert os.environ["SHELF_LIBRARY_DIR"] == str(tmp_path / "me" / "Shelf Library")

    monkeypatch.delenv("SHELF_DATA_DIR")
    monkeypatch.delenv("SHELF_LIBRARY_DIR")
    (folder / ".env").write_text("SHELF_LIBRARY_DIR=D:/Novels\n")
    desktop.prepare_environment(folder)
    assert "SHELF_LIBRARY_DIR" not in os.environ and "SHELF_DATA_DIR" in os.environ


def test_back_up_copies_the_database_and_drops_old_copies(tmp_path):
    import os

    db, folder = tmp_path / "shelf.db", tmp_path / "backups"
    assert desktop.back_up(db, folder, "0.1.0") is None
    with contextlib.closing(sqlite3.connect(db)) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("CREATE TABLE t (x)")
        c.execute("INSERT INTO t VALUES (7)")
        c.commit()
        copy = desktop.back_up(db, folder, "0.1.0+gabc")  # while it's open, too
    assert copy.name == "shelf-before-update-from-0.1.0+gabc.db"
    with contextlib.closing(sqlite3.connect(copy)) as c:
        assert c.execute("SELECT x FROM t").fetchall() == [(7,)]
    for i in range(5):
        made = desktop.back_up(db, folder, f"0.2.{i}")
        os.utime(made, (2_000_000_000 + i, 2_000_000_000 + i))
    assert sorted(p.name for p in folder.iterdir()) == [
        f"shelf-before-update-from-0.2.{i}.db" for i in (2, 3, 4)]


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0"])
def test_a_taken_port_is_left_alone(address):
    with socket.socket() as s:
        s.bind((address, 0))
        s.listen()
        taken = s.getsockname()[1]
        assert not desktop.port_is_free(taken)
        assert desktop.choose_port(taken) != taken
    assert desktop.port_is_free(taken) and desktop.choose_port(taken) == taken


def test_newer_release():
    def release(tag, *assets):
        return {"tag_name": tag, "assets": [{"name": a} for a in assets]}

    setup = "Shelf-Setup-0.10.0.exe"
    assert desktop.newer_release(release("v0.10.0", setup), "0.9.1") == "0.10.0"
    assert desktop.newer_release(release("v0.10.0", setup), "0.10.0") is None
    assert desktop.newer_release(release("v0.9.0", setup), "0.10.0") is None
    assert desktop.newer_release(release("v0.10.0", "shelf-0.10.0.tar.gz"), "0.9.1") is None
    assert desktop.newer_release({}, "0.9.1") is None


def test_only_this_computer_unless_the_phone_may_connect(tmp_path, monkeypatch):
    from shelf.config import settings

    monkeypatch.setattr(settings, "password", None)
    monkeypatch.setattr(settings, "allowed_hosts", "")
    app = desktop.App(tmp_path)
    assert app.apply_access() == "127.0.0.1"
    assert settings.password is None and settings.allowed_hosts == desktop.LOCAL_NAMES

    app.options.phone = True
    assert app.apply_access() == "0.0.0.0"
    password = settings.password.get_secret_value()
    assert len(password) == 14 and settings.allowed_hosts == ""
    assert desktop.Options.load(app.options_file).phone_password == password
    assert ("Password", password) in app.phone_window()["rows"]
    app.apply_access()
    assert settings.password.get_secret_value() == password  # the same one next time

    app.options.phone = False
    app.apply_access()
    assert settings.password is None and settings.allowed_hosts == desktop.LOCAL_NAMES

    app._own_password = SecretStr("mine")  # SHELF_PASSWORD
    app.options.phone = True
    app.apply_access()
    assert settings.password.get_secret_value() == "mine"
    assert "mine" not in str(app.phone_window()) and "SHELF_PASSWORD" in app.phone_window()["note"]


def test_the_server_starts_stops_and_starts_again(client, tmp_path, monkeypatch):  # noqa: F811
    from shelf.config import settings

    monkeypatch.setattr(settings, "password", None)
    monkeypatch.setattr(settings, "allowed_hosts", "")
    app = desktop.App(tmp_path / "Shelf")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        app.options.port = s.getsockname()[1]
    port = app.options.port
    for _ in range(2):
        app.start_server()
        try:
            assert app.options.port == port and desktop.is_answering(port)
        finally:
            app.stop_server()
        assert not desktop.is_answering(port)


@windows_only
def test_one_copy_runs_and_quits_when_asked():
    names = {"mutex": "Local\\ShelfTestRunning", "event": "Local\\ShelfTestQuit"}
    assert desktop.ask_to_quit(1, **names)  # none is running
    first = desktop.OnlyCopy(**names)
    second = desktop.OnlyCopy(**names)
    assert first.first and not second.first
    second.close()
    assert desktop.is_running(names["mutex"])
    assert not desktop.ask_to_quit(0.5, **names)  # it was asked, but hasn't ended

    def end():
        first.wait_for_quit()
        first.close()

    waiting = threading.Thread(target=end)
    waiting.start()
    assert desktop.ask_to_quit(10, **names)
    waiting.join(5)
    assert not desktop.is_running(names["mutex"])


@windows_only
@pytest.mark.parametrize("way", ["button", "escape", "corner"])
def test_the_window_copies_and_closes(tmp_path, way):
    import subprocess

    from shelf.desktop_window import InfoWindow

    app = desktop.App(tmp_path)
    app.options.phone_password = f"pass-word-{way}"
    window = InfoWindow(**app.phone_window())
    root, closed = window.root, []
    root.bind("<Destroy>", lambda e: closed.append(True), add=True)
    window.copy_buttons["Password"].invoke()
    assert window.copy_buttons["Password"].cget("text") == "Copied"
    if way == "button":
        root.after(300, window.close_button.invoke)
    elif way == "escape":
        root.after(300, lambda: (root.focus_force(), root.event_generate("<Escape>")))
    else:
        root.after(300, lambda: root.tk.call(*root.tk.splitlist(
            root.protocol("WM_DELETE_WINDOW") or "destroy .")))
    root.after(10_000, root.quit)  # rather than hang
    window.show()
    assert closed, "it stayed open"
    # The password can still be pasted once the window has gone.
    pasted = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                            capture_output=True, text=True, timeout=30).stdout.strip()
    assert pasted == f"pass-word-{way}"
