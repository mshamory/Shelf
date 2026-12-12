"""E-books for a novel captured from the browser: uploaded as its volumes, or combined in
from a folder copied into the library. The books' chapters replace the captured ones."""

from html import unescape

from sqlmodel import Session, select

from .conftest import build_wacz
from .test_app import client  # noqa: F401  (fixture)
from .test_capture import page
from .test_epub import make_epub, text


def volume(folder, v: int, numbers: range):
    docs = {f"c{n}.xhtml": f"<h1>Chapter {n}</h1>{text(n)}" for n in numbers}
    return make_epub(folder / f"Night Train - Volume {v}.epub", docs, None,
                     title=f"Night Train Vol. {v}")


def captured_novel(client, numbers=(1, 2, 3)) -> int:  # noqa: F811
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    for n in numbers:
        client.post(f"/api/novels/{nid}/chapters",
                    json={"url": f"https://example.com/night-train/chapter-{n}", "html": page(n)})
    return nid


def chapters(nid: int):
    from shelf.db import Chapter, ChapterVersion, Novel, get_engine

    with Session(get_engine()) as s:
        novel = s.get(Novel, nid)
        rows = s.exec(select(Chapter).where(Chapter.novel_id == nid)
                      .order_by(Chapter.position)).all()
        versions = {c.number: [(v.reason, v.get("origin"), "dawn" in v.content_html)
                               for v in s.exec(select(ChapterVersion).where(
                                   ChapterVersion.chapter_id == c.id))]
                    for c in rows}
        last = next((c.number for c in rows if c.id == novel.last_chapter_id), None)
        return novel, [(c.season, c.number, c.origin) for c in rows], versions, last


def test_volumes_uploaded_to_a_captured_novel(client, tmp_path):  # noqa: F811
    nid = captured_novel(client)
    second = chapters(nid)[1]
    client.post("/api/progress", json={"chapter_id": _id(nid, 2), "position": 0.5})
    assert second == [(None, n, "browser") for n in (1, 2, 3)]

    books = [volume(tmp_path, 1, range(1, 3)), volume(tmp_path, 2, range(3, 5))]
    r = client.post("/upload", files=[("files", (p.name, p.read_bytes())) for p in books],
                    data={"novel": str(nid)})
    assert "Added 2 volumes to “Night Train”; 4 chapters in all" in r.text
    assert "The e-book replaced 3 captured chapters; they stay in the chapter's history" in unescape(r.text)
    novel, rows, versions, last = chapters(nid)
    assert novel.wacz_path == "uploads/Night Train/"
    # Continuous numbers across the volumes: the captures (without a volume) still match.
    assert rows == [(1, 1, "archive"), (1, 2, "archive"), (2, 3, "archive"), (2, 4, "archive")]
    assert versions == {n: [("Replaced by the e-book", "browser", True)] for n in (1, 2, 3)} | {
        4: []}
    assert last == 2 and novel.last_position == 0.5
    assert "Add volumes" in client.get(f"/novel/{nid}").text

    # A re-import keeps the history with its chapters; nothing is replaced again.
    client.post(f"/novel/{nid}/reimport")
    assert chapters(nid)[2] == versions and chapters(nid)[3] == 2
    # The capture can be put back from the history.
    ch3 = _id(nid, 3)
    vid = _versions(ch3)[0]
    client.post(f"/chapter/{ch3}/history/{vid}/restore")
    assert "dawn" in client.get(f"/chapter/{ch3}").text


def test_ebooks_for_a_novel_with_its_own_archive_are_refused(client, tmp_path):  # noqa: F811
    from shelf.config import settings

    build_wacz(settings.library_dir / "night-train.wacz")
    from shelf.library import scan_library

    scan_library()
    p = volume(tmp_path, 1, range(1, 3))
    r = client.post("/upload", files=[("files", (p.name, p.read_bytes()))],
                    data={"novel": "1", "volumes": "true"})
    assert "e-books can't be added to it as volumes" in unescape(r.text)
    assert len(client.get("/api/novels").json()["novels"]) == 1


def test_combine_a_folder_of_volumes_into_a_captured_novel(client):  # noqa: F811
    from shelf.config import settings
    from shelf.library import scan_library

    nid = captured_novel(client, (1, 2))
    folder = settings.library_dir / "Night Train"
    folder.mkdir()
    volume(folder, 1, range(1, 3))
    volume(folder, 2, range(3, 5))
    scan_library()
    other = next(n["id"] for n in client.get("/api/novels").json()["novels"] if n["id"] != nid)
    page_html = client.get(f"/novel/{other}").text
    assert "Combine with a captured novel" in page_html
    assert "Combine with" not in client.get(f"/novel/{nid}").text  # it has no archive

    r = client.post(f"/novel/{other}/combine", data={"into": str(nid)})
    assert r.url.path == f"/novel/{nid}"
    assert "4 chapters in all. The e-book replaced 2 captured chapters" in r.text
    novel, rows, versions, _ = chapters(nid)
    assert novel.wacz_path == "Night Train/" and [n for _, n, _ in rows] == [1, 2, 3, 4]
    assert all(o == "archive" for _, _, o in rows) and len(versions[1]) == 1
    assert client.get(f"/novel/{other}").status_code == 404
    # The next scan finds the folder in this novel.
    scan_library()
    assert [n["id"] for n in client.get("/api/novels").json()["novels"]] == [nid]

    # Only into a novel without an archive.
    r = client.post(f"/novel/{nid}/combine", data={"into": str(nid)})
    assert "Only a novel with an archive" in r.text


def _id(nid: int, number: float) -> int:
    from shelf.db import Chapter, get_engine

    with Session(get_engine()) as s:
        return s.exec(select(Chapter.id).where(Chapter.novel_id == nid,
                                               Chapter.number == number)).one()


def _versions(chapter_id: int) -> list[int]:
    from shelf.db import ChapterVersion, get_engine

    with Session(get_engine()) as s:
        return list(s.exec(select(ChapterVersion.id).where(
            ChapterVersion.chapter_id == chapter_id)))
