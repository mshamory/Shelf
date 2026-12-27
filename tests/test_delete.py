"""Deleting chapters, and hidden chapters in the check for missing ones."""

from sqlmodel import Session, select

from .conftest import build_wacz, chapter_html
from .test_app import client  # noqa: F401  (fixture)
from .test_epub import make_epub, xhtml


def state(nid=1):
    from shelf.db import Chapter, Novel, get_engine

    with Session(get_engine()) as s:
        novel = s.get(Novel, nid)
        chapters = s.exec(select(Chapter).where(Chapter.novel_id == nid)
                          .order_by(Chapter.position)).all()
        return novel, {c.number: c for c in chapters}


def wacz_novel():
    from shelf.config import settings
    from shelf.library import scan_library

    build_wacz(settings.library_dir / "night-train.wacz")  # chapters 1, 2, 3, 10
    scan_library()


def test_hidden_chapters_leave_their_numbers_missing(client):  # noqa: F811
    wacz_novel()
    _, ch = state()
    assert "6 missing" in client.get("/").text
    client.post(f"/chapter/{ch[2].id}/toggle-hidden")
    assert "7 missing" in client.get("/").text
    page = client.get("/novel/1").text
    assert "7 chapters missing" in page and "Missing: chapter 2 <small>" in page
    client.post(f"/chapter/{ch[2].id}/toggle-hidden")
    assert "6 missing" in client.get("/").text


def test_delete_chapters_from_a_wacz(client):  # noqa: F811
    from shelf.config import settings

    wacz_novel()
    _, ch = state()
    client.post("/api/progress", json={"chapter_id": ch[3].id, "position": 0.4})
    r = client.post(f"/chapter/{ch[2].id}/delete")
    assert "“Chapter 2” deleted. Re-imports of the archive leave it out." in r.text
    assert "1 page of the archive deleted." in r.text and "Bring them back" in r.text
    # Your place, in a deleted chapter, moves to the end of the one before.
    client.post(f"/chapter/{ch[3].id}/delete")
    novel, now = state()
    assert sorted(now) == [1, 10]
    assert novel.last_chapter_id == ch[1].id and novel.last_position == 1.0

    # Re-imports leave them out.
    client.post("/novel/1/reimport")
    _, now = state()
    assert sorted(now) == [1, 10]
    assert "8 missing" in client.get("/").text

    # A capture: deleted with its raw page; the archive chapter it replaced stays out too.
    r = client.post("/api/novels/1/chapters", json={
        "url": "https://example.com/novel/chapter-one-again/", "html": chapter_html(1)}).json()
    assert r["action"] == "replaced"
    _, now = state()
    raw = settings.data_dir / now[1].capture_file
    assert raw.is_file()
    r = client.post(f"/chapter/{now[1].id}/delete")
    assert "deleted" in r.text and not raw.exists()
    client.post("/novel/1/reimport")
    novel, now = state()
    assert sorted(now) == [10] and len(novel.deleted_urls) == 4

    # Brought back: what the archive has (not the capture).
    r = client.post("/novel/1/restore-deleted")
    assert "Brought back what the archive has of 4 deleted pages" in r.text
    novel, now = state()
    assert sorted(now) == [1, 2, 3, 10] and novel.deleted_urls == []
    assert all(c.origin == "archive" for c in now.values())


def test_chapters_from_an_ebook_are_hidden_not_deleted(client):  # noqa: F811
    from shelf.config import settings
    from shelf.library import scan_library

    text = "<p>" + "The road went on. " * 120 + "</p>"
    make_epub(settings.library_dir / "Book.epub",
              {f"c{n}.xhtml": xhtml(f"<h1>Chapter {n}</h1>{text}") for n in (1, 2)},
              [(f"Chapter {n}", f"c{n}.xhtml") for n in (1, 2)])
    scan_library()
    _, ch = state()
    page = client.get("/novel/1?hidden=1").text
    assert f'action="/chapter/{ch[1].id}/toggle-hidden"' in page
    assert f'action="/chapter/{ch[1].id}/delete"' not in page
    r = client.post(f"/chapter/{ch[1].id}/delete")
    assert "can&#39;t be deleted; hide them instead" in r.text
    assert sorted(state()[1]) == [1, 2]


def test_captured_novel_chapters_can_be_deleted(client):  # noqa: F811
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    for n in (1, 2):
        client.post(f"/api/novels/{nid}/chapters", json={
            "url": f"https://example.com/novel/chapter-{n}/", "html": chapter_html(n)})
    _, ch = state(nid)
    assert f'action="/chapter/{ch[2].id}/delete"' in client.get(f"/novel/{nid}?hidden=1").text
    r = client.post(f"/chapter/{ch[2].id}/delete")
    assert "“Chapter 2: Night Train” deleted." in r.text and "Re-imports" not in r.text
    novel, now = state(nid)
    assert sorted(now) == [1] and not novel.deleted_urls


def test_sending_a_hidden_chapters_page_shows_it_again(client):  # noqa: F811
    wacz_novel()
    _, ch = state()
    url = ch[2].url
    client.post(f"/chapter/{ch[2].id}/toggle-hidden")
    found = client.get("/api/captures", params={"url": url}).json()["chapters"]
    assert [c["hidden"] for c in found] == [True]
    r = client.post("/api/novels/1/chapters", json={"url": url, "html": chapter_html(2)}).json()
    assert r["action"] == "replaced"
    _, now = state()
    assert not now[2].hidden and "6 missing" in client.get("/").text
