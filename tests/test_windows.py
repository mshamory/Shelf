"""What Shelf needs on Windows, and the check of where requests come from."""

import pytest
from sqlmodel import Session, select

from .conftest import build_wacz
from .test_app import client  # noqa: F401  (fixture)


def test_paths_in_the_database_use_forward_slashes(client):  # noqa: F811
    from shelf.config import settings
    from shelf.db import Chapter, Novel, get_engine
    from shelf.library import scan_library

    (settings.library_dir / "sub").mkdir()
    build_wacz(settings.library_dir / "sub" / "night-train.wacz")
    scan_library()
    nid = client.post("/api/novels", json={"title": "Sent"}).json()["novel"]["id"]
    html = "<html><head><title>Chapter 1</title></head><body><main>" + (
        "<p>" + "The train rattled on through the night. " * 40 + "</p>") + "</main></body></html>"
    r = client.post(f"/api/novels/{nid}/chapters", json={"url": "https://ex.com/s/1", "html": html})
    assert r.status_code < 300, r.text
    with Session(get_engine()) as s:
        assert s.get(Novel, 1).wacz_path == "sub/night-train.wacz"
        ch = s.exec(select(Chapter).where(Chapter.novel_id == nid)).one()
        assert ch.capture_file.startswith(f"captures/{nid}/")


def test_paths_saved_with_backslashes_are_converted(client):  # noqa: F811
    from shelf.db import Chapter, ChapterVersion, Novel, _forward_slashes, get_engine

    with Session(get_engine()) as s:
        novel = Novel(wacz_path="sub\\a.wacz", title="A")
        s.add(novel)
        s.flush()
        ch = Chapter(novel_id=novel.id, position=0, title="1", url="https://ex.com/a\\b",
                     capture_file="captures\\1\\x.html.gz")
        s.add(ch)
        s.add(ChapterVersion(novel_id=novel.id, fields={"capture_file": "captures\\1\\y.html.gz",
                                                        "title": "Old"}))
        s.add(ChapterVersion(novel_id=novel.id, fields={"capture_file": None, "title": "None"}))
        s.commit()
    with get_engine().begin() as conn:
        _forward_slashes(conn)
    with Session(get_engine()) as s:
        assert s.exec(select(Novel)).one().wacz_path == "sub/a.wacz"
        ch = s.exec(select(Chapter)).one()
        assert ch.capture_file == "captures/1/x.html.gz" and ch.url == "https://ex.com/a\\b"
        assert [v.fields for v in s.exec(select(ChapterVersion).order_by(ChapterVersion.id))] == [
            {"capture_file": "captures/1/y.html.gz", "title": "Old"},
            {"capture_file": None, "title": "None"}]


def test_extension_files_skip_links_git_wrote_as_text(tmp_path, monkeypatch):
    from shelf import extensions

    shared, android = tmp_path / "extension", tmp_path / "extension-android"
    (shared / "icons").mkdir(parents=True)
    android.mkdir()
    (shared / "popup.js").write_text("// the real script")
    (shared / "icons" / "16.png").write_bytes(b"png")
    (android / "popup.js").write_text("../extension/popup.js")
    (android / "icons").write_text("../extension/icons")
    (android / "manifest.json").write_text("{}")
    monkeypatch.setitem(extensions.SOURCES, "android", [shared, android])
    files = extensions.files("android")
    assert set(files) == {"popup.js", "icons/16.png", "manifest.json"}
    assert files["popup.js"] == shared / "popup.js"


def test_no_origin_check_by_default(client):  # noqa: F811
    from shelf.config import Settings

    assert Settings(_env_file=None).allowed_hosts == ""
    r = client.post("/api/novels", json={"title": "A"},
                    headers={"Host": "shelf.lan", "Origin": "https://other.example"})
    assert r.status_code == 201


@pytest.mark.parametrize(("host", "origin", "ok"), [
    ("localhost:8000", None, True),  # an app
    ("localhost:8000", "http://localhost:8000", True),
    ("127.0.0.1:8000", "http://127.0.0.1:8000", True),
    ("[::1]:8000", "http://[::1]:8000", True),
    ("LOCALHOST:8000", "http://localhost:8000", True),
    ("localhost:8000", "chrome-extension://abcdef", True),
    ("localhost:8000", "moz-extension://abcdef", True),
    ("localhost:8000", "https://other.example", False),
    ("localhost:8000", "http://localhost:3000", False),  # another app on this computer
    ("localhost:8000", "null", False),
    ("other.example:8000", "http://other.example:8000", False),  # DNS rebinding
    ("", None, False),
])
def test_origin_check(client, monkeypatch, host, origin, ok):  # noqa: F811
    from shelf.config import settings

    monkeypatch.setattr(settings, "allowed_hosts", "localhost, 127.0.0.1, [::1]")
    headers = {"Host": host} | ({"Origin": origin} if origin else {})
    r = client.post("/api/novels", json={"title": "A"}, headers=headers)
    assert r.status_code == (201 if ok else 403), r.text


def test_origin_check_leaves_links_from_other_sites_alone(client, monkeypatch):  # noqa: F811
    from shelf.config import settings

    monkeypatch.setattr(settings, "allowed_hosts", "localhost")
    other = {"Origin": "https://other.example"}
    assert client.get("/", headers={"Host": "localhost:8000"} | other).status_code == 200
    assert client.get("/", headers={"Host": "other.example"}).status_code == 403
