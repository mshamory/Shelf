"""The browser extension's API: novels from NovelUpdates pages, chapters sent as displayed."""

import pytest

from .conftest import FIXTURES, PARA, build_wacz
from .test_app import client  # noqa: F401  (fixture)

NU_URL = "https://www.novelupdates.com/series/night-train/"


def page(n: int, extra: str = "", title: str | None = None) -> str:
    title = title or f"Night Train - Chapter {n}: Stop {n} | Example Reads"
    return (f"<html><head><title>{title}</title>"
            '<meta property="og:site_name" content="Example Reads"></head><body>'
            f"<nav>Home | Novels</nav><article><h1>Chapter {n}: Stop {n}</h1>"
            f"{PARA}{PARA.replace('night', 'dawn')}{extra}</article>"
            "<footer>Comments</footer></body></html>")


def test_create_novel_from_novelupdates_and_add_chapters(client):  # noqa: F811
    nu = (FIXTURES / "nu_series.html").read_text(encoding="utf-8")
    r = client.post("/api/novels", json={"novelupdates": {"url": NU_URL, "html": nu}})
    assert r.status_code == 201, r.text
    novel = r.json()["novel"]
    assert novel["title"] and not novel["has_archive"]
    # The same series page again finds the novel instead of creating another.
    again = client.post("/api/novels", json={"novelupdates": {"url": NU_URL, "html": nu}})
    assert again.json() == {"novel": again.json()["novel"], "created": False}
    assert again.json()["novel"]["id"] == novel["id"]

    nid = novel["id"]
    url = "https://example.com/night-train/chapter-2"
    preview = client.post(f"/api/novels/{nid}/chapters",
                          json={"url": url, "html": page(2), "dry_run": True}).json()
    assert preview["action"] == "added" and preview["chapter"]["id"] is None
    assert preview["chapter"]["title"] == "Chapter 2: Stop 2"
    assert preview["chapter"]["number"] == 2

    r = client.post(f"/api/novels/{nid}/chapters", json={"url": url, "html": page(2)})
    assert r.status_code == 200 and r.json()["action"] == "added"
    client.post(f"/api/novels/{nid}/chapters",
                json={"url": "https://example.com/night-train/chapter-1", "html": page(1)})
    # Sending a chapter again replaces the earlier capture.
    r = client.post(f"/api/novels/{nid}/chapters", json={"url": url, "html": page(2, PARA)})
    assert r.json()["action"] == "updated"

    html = client.get(f"/novel/{nid}").text
    assert html.index("Chapter 1: Stop 1") < html.index("Chapter 2: Stop 2")
    assert "Re-import" not in html
    reader = client.get(r.json()["chapter"]["url"]).text
    assert "dawn" in reader and "Comments" not in reader and "Home | Novels" not in reader

    # The picker suggests this novel for the next chapter on that site.
    picks = client.get("/api/novels", params={"url": "https://example.com/night-train/chapter-3"})
    assert picks.json()["novels"][0]["id"] == nid


def test_captured_chapter_replaces_archive_chapter_and_survives_reimport(client):  # noqa: F811
    from shelf.config import settings
    from shelf.library import scan_library

    build_wacz(settings.library_dir / "night-train.wacz")  # chapters 1, 2, 3, 10
    scan_library()
    picks = client.get("/api/novels", params={"url": "https://example.com/night-train/ch-4"})
    nid = picks.json()["novels"][0]["id"]

    r = client.post(f"/api/novels/{nid}/chapters", json={
        "url": "https://elsewhere.example/nt/2", "html": page(2, title="Chapter 2: Stop 2")})
    assert r.json()["action"] == "replaced", r.text
    client.post(f"/api/novels/{nid}/chapters", json={
        "url": "https://elsewhere.example/nt/5", "html": page(5, title="Chapter 5: Stop 5")})

    assert client.post(f"/novel/{nid}/reimport").status_code in (200, 303)
    html = client.get(f"/novel/{nid}").text
    assert html.count("Stop 2") == 1 and "Stop 5" in html  # the capture won, nothing duplicated
    assert html.index("Stop 2") < html.index("Stop 5")
    assert "Missing: chapters 6–9" in html

    # If the archive disappears, captured chapters stay (the rest goes).
    (settings.library_dir / "night-train.wacz").unlink()
    scan_library()
    html = client.get(f"/novel/{nid}").text
    assert "Stop 2" in html and "Stop 5" in html and "Pages sent from the browser" in html


def test_placeholder_and_error_pages_are_refused(client):  # noqa: F811
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    loading = ("<html><head><title>Chapter 9</title></head><body><article>"
               "<p>Verifying access…</p>" + "<p>Theme settings and colours for reading.</p>" * 10
               + "</article></body></html>")
    r = client.post(f"/api/novels/{nid}/chapters", json={"url": "https://ex.com/9", "html": loading})
    assert r.status_code == 422 and "finished loading" in r.json()["detail"]
    bot = "<html><head><title>Just a moment...</title></head><body>" + PARA * 3 + "</body></html>"
    r = client.post(f"/api/novels/{nid}/chapters", json={"url": "https://ex.com/9", "html": bot})
    assert r.status_code == 422


def test_cors_allows_extension_origins(client):  # noqa: F811
    r = client.options("/api/novels", headers={
        "Origin": "moz-extension://abc", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert r.headers.get("access-control-allow-origin") == "moz-extension://abc"
    r = client.options("/api/novels", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def shelf_dir():
    from pathlib import Path

    import shelf

    return Path(shelf.__file__).parent


def test_extension_zip(client):  # noqa: F811
    import io
    import json
    import zipfile

    z = zipfile.ZipFile(io.BytesIO(client.get("/extension.zip").content))
    assert {"manifest.json", "popup.html", "popup.js", "capture.js", "background.js"} <= set(
        z.namelist())
    assert json.loads(z.read("manifest.json"))["manifest_version"] == 3

    # For Firefox on Android: the same scripts, its own manifest and pages, and nothing that
    # needs shortcuts or the toolbar badge.
    r = client.get("/extension-android.zip")
    assert 'filename="shelf-capture-android.zip"' in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"manifest.json", "popup.html", "popup.js", "capture.js", "android.css"} <= names
    assert "background.js" not in names
    manifest = json.loads(z.read("manifest.json"))
    assert "gecko_android" in manifest["browser_specific_settings"]
    assert not {"commands", "background", "optional_host_permissions"} & manifest.keys()
    popup = z.read("popup.html").decode()
    assert 'id="auto-send"' in popup and 'id="badge"' not in popup
    assert z.read("popup.js") == (shelf_dir() / "extension" / "popup.js").read_bytes()


def test_header_metadata_and_author_card_are_trimmed(client):  # noqa: F811
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    html = ("<html><head><title>Chapter 14 - Night Train | Example Reads</title></head><body>"
            "<main><article><h2><span>Chapter 14</span></h2>"
            "<p><span>12 min read</span> <span>·</span> <span>11 Oct 2026</span></p>"
            "<p>Chapter 14: Trample the Gates</p>" + PARA + PARA.replace("night", "dusk")
            + '<div><img src="https://ex.com/a.jpg" alt="akaza">'
            "<p>Meet the author</p><a href='/user/a'>akaza</a></div>"
            "<p>Water is Good, Akaza is Water.</p></article></main></body></html>")
    r = client.post(f"/api/novels/{nid}/chapters",
                    json={"url": "https://ex.com/s/14", "html": html}).json()
    assert r["chapter"]["title"] == "Chapter 14: Trample the Gates"
    reader = client.get(r["chapter"]["url"]).text
    assert "dusk" in reader
    assert "Meet the author" not in reader and "Akaza is Water" not in reader
    assert "min read" not in reader and "a.jpg" not in reader


def test_reimport_reextracts_captures(client, monkeypatch):  # noqa: F811
    from shelf import capture
    from shelf.config import settings
    from shelf.library import scan_library

    build_wacz(settings.library_dir / "night-train.wacz")
    scan_library()
    nid = client.get("/api/novels").json()["novels"][0]["id"]
    client.post(f"/api/novels/{nid}/chapters", json={
        "url": "https://elsewhere.example/nt/5", "html": page(5, title="Chapter 5: Stop 5")})
    real = capture.extract_page

    def improved(url, html, series):
        c = real(url, html, series)
        c.title += " (improved)"
        return c

    monkeypatch.setattr(capture, "extract_page", improved)
    client.post(f"/novel/{nid}/reimport")
    assert "Chapter 5: Stop 5 (improved)" in client.get(f"/novel/{nid}").text


def test_delete_novel_without_chapters(client):  # noqa: F811
    from shelf.config import settings
    from shelf.library import scan_library

    nid = client.post("/api/novels", json={"title": "Empty One"}).json()["novel"]["id"]
    assert "Delete this novel" in client.get(f"/novel/{nid}").text
    r = client.post(f"/novel/{nid}/delete", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/?msg=")
    assert client.get(f"/novel/{nid}").status_code == 404

    # Novels with chapters (even hidden ones) can't be deleted.
    build_wacz(settings.library_dir / "night-train.wacz")
    scan_library()
    full = client.get("/api/novels").json()["novels"][0]["id"]
    assert "Delete this novel" not in client.get(f"/novel/{full}").text
    r = client.post(f"/novel/{full}/delete", follow_redirects=False)
    assert "error=" in r.headers["location"]
    assert client.get(f"/novel/{full}").status_code == 200

    # An archive nothing could be imported from: delete the novel and, optionally, the file.
    bad = settings.library_dir / "broken.wacz"
    bad.write_bytes(b"not a zip")
    scan_library()
    broken = next(n["id"] for n in client.get("/api/novels").json()["novels"]
                  if n["chapters"] == 0)
    assert "Also delete the archive file" in client.get(f"/novel/{broken}").text
    client.post(f"/novel/{broken}/delete", data={"delete_file": "true"})
    assert not bad.exists()
    scan_library()
    assert all(n["chapters"] for n in client.get("/api/novels").json()["novels"])


def test_parts_of_one_chapter_are_kept_apart(client):  # noqa: F811
    from shelf.config import settings
    from shelf.library import scan_library

    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]

    def send(n: str) -> dict:
        title = f"Night Train Ch.{n}"
        return client.post(f"/api/novels/{nid}/chapters", json={
            "url": f"https://ex.com/night-train-ch-{n.replace('.', '-')}/",
            "html": page(0, title=title).replace("Chapter 0: Stop 0", title)}).json()

    assert send("228.2")["action"] == "added"
    assert send("228.1")["action"] == "added"
    assert send("228")["action"] == "added"
    html = client.get(f"/novel/{nid}").text
    assert html.index("Ch.228<") < html.index("Ch.228.1") < html.index("Ch.228.2")

    assert send("228.1")["action"] == "updated"

    # A captured part of an archived chapter doesn't replace it, on capture or re-import.
    build_wacz(settings.library_dir / "night-train.wacz")  # chapters 1, 2, 3, 10
    scan_library()
    arch = client.get("/api/novels", params={"url": "https://example.com/night-train/ch-4"})
    aid = arch.json()["novels"][0]["id"]
    r = client.post(f"/api/novels/{aid}/chapters", json={
        "url": "https://elsewhere.example/nt/2-1", "html": page(2, title="Chapter 2.1: Half")})
    assert r.json()["action"] == "added"
    client.post(f"/novel/{aid}/reimport")
    html = client.get(f"/novel/{aid}").text
    import re
    titles = re.findall(r"<a href=\"/chapter/\d+\">([^<]*)</a>", html)
    assert "Chapter 2.1: Half" in titles and any(t.startswith("Chapter 2") and "2.1" not in t for t in titles), titles


def test_identify_novel_for_the_shortcut(client):  # noqa: F811
    from types import SimpleNamespace

    from shelf.capture import identify_novel

    a = SimpleNamespace(title="Night Train", alt_names=["NT", "The Long Night Train"])
    b = SimpleNamespace(title="Morning Bus", alt_names=[])
    url = "https://ex.com/novel/night-train/chapter-9"
    # Same folder as the novel's chapters.
    assert identify_novel(url, "Chapter 9", [(a, 3), (b, 2)]) is a
    # Only the same site: not enough, unless the name is in the title or URL.
    assert identify_novel("https://ex.com/p/123", "Chapter 9", [(a, 1), (b, 1)]) is None
    assert identify_novel("https://ex.com/p/123", "Morning Bus – Ch 9", [(a, 1), (b, 1)]) is b
    assert identify_novel("https://new.example/the-long-night-train-9", "", [(a, 0), (b, 0)]) is a
    # Short alternative names are too vague.
    assert identify_novel("https://new.example/nt-9", "NT 9", [(a, 0), (b, 0)]) is None
    # Two equally good candidates: no answer.
    c = SimpleNamespace(title="Night Train", alt_names=[])
    assert identify_novel("https://x.example/night-train-9", "", [(a, 0), (c, 0)]) is None

    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    client.post(f"/api/novels/{nid}/chapters",
                json={"url": "https://example.com/night-train/chapter-1", "html": page(1)})
    r = client.get("/api/novels", params={"url": "https://example.com/night-train/chapter-2",
                                          "title": "Chapter 2"}).json()
    assert r["identified"] == nid
    r = client.get("/api/novels", params={"url": "https://other.example/x/2"}).json()
    assert r["identified"] is None


def test_dated_blog_posts_match_by_post_name():
    """Posts filed by date: two series posted on the same day share a folder, but only the
    post name tells which series a page belongs to."""
    from shelf.capture import match_score

    safe_city = ["https://blog.example/2026/09/07/safe-city-ch-133/",
                 "https://blog.example/2026/09/08/safe-city-ch-134-1/"]
    page_parts = 4  # 2026 / 09 / 07 / post
    assert match_score("https://blog.example/2026/09/07/rules-ch-134/", safe_city) == 1
    assert match_score("https://blog.example/2026/10/02/safe-city-ch-150/",
                       safe_city) == page_parts
    # Ordinary folders work as before.
    assert match_score("https://ex.com/novel/a/chapter-3", ["https://ex.com/novel/a/c-2"]) == 3


def test_posts_at_the_top_of_a_site_match_by_post_name():
    """Every series posted at the site's top level (/series-volume-1-chapter-3-name/): the
    post name up to its number tells the series, not the (shared) folder."""
    from types import SimpleNamespace

    from shelf.capture import identify_novel, match_score

    witch = ["https://kat.example/millennium-witch-volume-3-chapter-307-is-anyone-there/"]
    game = ["https://kat.example/abstract-instance-game-volume-1-chapter-244-too-miserable/"]
    page = "https://kat.example/abstract-instance-game-volume-1-chapter-245-next/"
    assert (match_score(page, game), match_score(page, witch)) == (2, 1)
    a = SimpleNamespace(title="Is the Instance You Made Actually Meant for Players?",
                        alt_names=[])
    b = SimpleNamespace(title="Millennium Witch", alt_names=[])
    assert identify_novel(page, "", [(a, 2), (b, 1)]) is a
    assert identify_novel("https://kat.example/other-chapter-1/", "", [(a, 1), (b, 1)]) is None


def test_chapter_name_after_the_number_is_kept():
    """"Series – Volume 1, Chapter 235 – Execution – Site": the name is a part of its own,
    kept when the page's heading has it; a series name after the number isn't."""
    from shelf.capture import clean_title

    url = "https://katreadingcafe.com/abstract-instance-game-volume-1-chapter-235-execution/"
    raw = "Abstract Instance Game – Volume 1, Chapter 235 – Execution – Kat Reading Cafe"
    head = "<h1>Abstract Instance Game – Volume 1, Chapter 235 – Execution</h1>"
    assert clean_title(raw, url, head, "Is the Instance") == "Volume 1, Chapter 235 – Execution"
    assert clean_title("Chapter 14 - Other Name | Example Reads", "https://ex.com/14",
                       "<h1>Chapter 14</h1>", "Night Train") == "Chapter 14"


def test_reader_that_moves_between_chapters_without_loading(client):  # noqa: F811
    """fenrirealm.com: <title> follows the chapter read, og:title stays at the one first
    opened; the chapter's name is its first line after a "12 min read" header, and a
    "Finished this chapter? Try these next." box follows the text."""
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    body = "".join(f"<p>Line {i} of the night train rolling on and on and on.</p>"
                   for i in range(40))
    html = ("<html><head><title>\n\t\tNight Train - Chapter 12\n\t\t - Fenrir Realm\n\t"
            "</title><meta property=\"og:title\" content=\"Night Train Chapter 10\">"
            "<meta property=\"og:site_name\" content=\"Fenrir Realm\"></head><body><main>"
            "<div><h2>Chapter 12</h2><p>12 min read · 1 Jan 2027</p></div><div>"
            "<p>Chapter 12: The Last Stop</p>" + body + "</div><div><p>Finished this chapter? "
            "Try these next.</p><h3>Morning Bus</h3><p>by someone</p><p>Fantasy · 130 "
            "chapters</p></div></main></body></html>")
    r = client.post(f"/api/novels/{nid}/chapters",
                    json={"url": "https://fenrirealm.example/series/night-train/12",
                          "html": html}).json()
    assert (r["chapter"]["title"], r["chapter"]["number"]) == ("Chapter 12: The Last Stop", 12)
    text = client.get(f"/chapter/{r['chapter']['id']}").text
    assert "Line 39" in text and "Try these next" not in text and "min read" not in text


def test_page_without_title_uses_its_heading_and_article(client):  # noqa: F811
    """A Next.js reader with no <title>: a "Chapter 9 · Volume 1" label, the chapter's name
    in <h1>, promo boxes around the one <article> that holds the text."""
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    html = ("<html><head><meta charset='utf-8'></head><body><nav>Home / Night Train / "
            "Chapter 9</nav><section><div><p>Chapter 9 · Volume 1</p></div>"
            "<div><h1>The Last Stop</h1></div>"
            "<p>Enjoying the story?</p><h2>Night Train</h2>"
            "<p>Bookmark to keep track, or leave a rating to help others discover it.</p>"
            f"<article>{PARA}{PARA.replace('night', 'dawn')}{PARA.replace('night', 'dusk')}"
            "</article><p>Discover more stories you may enjoy based on what you are reading.</p>"
            "</section><h2>Series You May Like</h2></body></html>")
    r = client.post(f"/api/novels/{nid}/chapters", json={
        "url": "https://haven.example/series/night-train/chapter-9", "html": html}).json()
    assert r["chapter"]["title"] == "Chapter 9: The Last Stop"
    assert r["chapter"]["number"] == 9
    reader = client.get(r["chapter"]["url"]).text
    assert "dusk" in reader
    assert "Enjoying the story" not in reader and "Discover more" not in reader
    assert "Volume 1" not in reader


def test_replaced_chapters_keep_their_history(client):  # noqa: F811
    """A capture sent to the wrong novel replaces a chapter; the original can be restored,
    also after re-imports, and the restore can be undone."""
    import re

    from sqlmodel import Session, select

    from shelf import db
    from shelf.config import settings
    from shelf.db import Chapter, ChapterVersion
    from shelf.library import scan_library

    build_wacz(settings.library_dir / "night-train.wacz")  # chapters 1, 2, 3, 10
    scan_library()
    nid = client.get("/api/novels").json()["novels"][0]["id"]

    def chapter2() -> Chapter:
        with Session(db.get_engine()) as s:
            return s.exec(select(Chapter).where(Chapter.novel_id == nid,
                                                Chapter.number == 2)).one()

    original = chapter2()
    wrong = {"url": "https://other.example/another-novel/2",
             "html": page(2, "<p>Wrong novel text.</p>", title="Chapter 2: Elsewhere")}
    dry = client.post(f"/api/novels/{nid}/chapters", json={**wrong, "dry_run": True}).json()
    assert dry["action"] == "replaced" and dry["other_page"]
    client.post(f"/api/novels/{nid}/chapters", json=wrong)
    # Sending the same page again changes nothing, so it adds no version.
    again = client.post(f"/api/novels/{nid}/chapters", json=wrong).json()
    assert again["action"] == "updated" and not again["other_page"]
    with Session(db.get_engine()) as s:
        assert len(s.exec(select(ChapterVersion)).all()) == 1

    client.post(f"/novel/{nid}/reimport")  # the capture stays, and so does its history
    ch = chapter2()
    assert ch.id == original.id and ch.origin == "browser"
    assert "1 earlier version" in client.get(f"/chapter/{ch.id}").text
    history = client.get(f"/chapter/{ch.id}/history").text
    assert original.url in history and "Replaced by a capture of https://other.example" in history
    vid = int(re.search(r"/history/(\d+)/restore", history).group(1))
    shown = client.get(f"/chapter/{ch.id}/history", params={"show": vid}).text
    assert original.content_html[:60] in shown

    r = client.post(f"/chapter/{ch.id}/history/{vid}/restore")
    assert r.status_code == 200 and "Restored the version from" in r.text
    ch = chapter2()
    assert (ch.url, ch.origin, ch.title) == (original.url, "archive", original.title)
    assert ch.content_html == original.content_html

    # A re-import recreates archive chapters; the history moves to the new one by URL.
    client.post(f"/novel/{nid}/reimport")
    ch = chapter2()
    assert ch.origin == "archive" and "Wrong novel" not in ch.content_html
    history = client.get(f"/chapter/{ch.id}/history").text
    assert "Replaced by restoring the version from" in history and wrong["url"] in history
    # Undo the restore: the capture comes back.
    vid = int(re.search(r"/history/(\d+)/restore", history).group(1))
    client.post(f"/chapter/{ch.id}/history/{vid}/restore")
    ch = chapter2()
    assert ch.origin == "browser" and "Wrong novel" in ch.content_html
    assert client.post(f"/chapter/{ch.id}/history/999/restore").status_code == 404


def test_captures_numbered_by_shared_title_pattern(client):  # noqa: F811
    """Pages titled "OVRMMO 12: Name" on a blog that files posts by date (some with a post
    number as the address): numbered by the titles once most of them follow the pattern;
    "No section" takes a chapter out of the side stories."""
    import re

    nid = client.post("/api/novels", json={"title": "Old Man VRMMO"}).json()["novel"]["id"]
    names = {12: "Arrows", 13: "Boots", 14: "Extra Edition; Forums", 15: "Bows"}
    for n, name in names.items():
        url = f"https://tl.example/2016/01/{n:02d}/" + (
            "1274/" if n == 13 else f"ovrmmo-{n}-{name.split(';')[0].lower().replace(' ', '-')}/")
        r = client.post(f"/api/novels/{nid}/chapters", json={
            "url": url, "html": page(n, title=f"OVRMMO {n}: {name} – TL Site").replace(
                f"Chapter {n}: Stop {n}", f"OVRMMO {n}: {name}")})
        assert r.status_code == 200, r.text
    html = client.get(f"/novel/{nid}?hidden=1").text
    numbers = [float(x) for x in re.findall(r'<small class="muted">#([\d.]+)</small>', html)]
    assert numbers == [12, 13, 14, 15]  # not 1274; the extra in the story's order
    assert "Side stories" not in html

    # A side story is put in its own section; "No section" takes it out.
    client.post(f"/api/novels/{nid}/chapters", json={
        "url": "https://tl.example/2016/02/01/side-story-a-day-off/",
        "html": page(1, title="Side Story: A Day Off – TL Site").replace(
            "Chapter 1: Stop 1", "Side Story: A Day Off")})
    html = client.get(f"/novel/{nid}?hidden=1").text
    assert "Side stories" in html and 'value="none"' in html
    ch = re.search(r'id="ch-(\d+)"[^>]*>\s*<span class="num">[^<]*</span>\s*<a href="/chapter/\d+">Side Story', html).group(1)
    client.post(f"/chapter/{ch}/edit", data={"title": "", "number": "14.5", "season": "none"})
    html = client.get(f"/novel/{nid}?hidden=1").text
    assert "Side stories" not in html
    assert html.index("OVRMMO 14:") < html.index("Side Story: A Day Off") < html.index("OVRMMO 15:")


def test_is_this_page_in_shelf(client):  # noqa: F811
    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    url = "https://example.com/night-train/chapter-2"
    client.post(f"/api/novels/{nid}/chapters", json={"url": url, "html": page(2)})
    # By its address, however it's written; not another page on the site.
    found = client.get("/api/captures", params={"url": url + "/"}).json()["chapters"]
    assert [(c["title"], c["novel"]["title"]) for c in found] == [("Chapter 2: Stop 2", "Night Train")]
    assert len(client.get("/api/captures", params={"url": url + "#comments"}).json()["chapters"]) == 1
    assert client.get("/api/captures", params={"url": url + "-x"}).json() == {"chapters": []}
    assert client.get("/api/captures", params={"url": url + "#/chapter-3"}).json() == {"chapters": []}
    assert client.get("/api/captures", params={"url": "about:blank"}).json() == {"chapters": []}

    def compare(html):
        return client.post("/api/captures/compare", json={"url": url, "html": html}).json()["chapters"]

    # The same text, around different page furniture, is the same.
    same = compare(page(2).replace("<footer>Comments</footer>", "<footer>12 comments</footer>"))
    assert same[0]["same"] is True and same[0]["chars"] == same[0]["captured_chars"]
    # A rewritten chapter differs, with both lengths.
    changed = compare(page(2, extra="<p>An extra paragraph the author added later on.</p>"))
    assert changed[0]["same"] is False and changed[0]["chars"] > changed[0]["captured_chars"]
    # Your own edit in Shelf doesn't count: it's compared with the page as captured.
    cid = same[0]["id"]
    client.post(f"/chapter/{cid}/text", data={"html": "<p>My own words.</p>"})
    assert compare(page(2))[0]["same"] is True


def test_phone_versions_of_a_site_are_the_same_site(client):  # noqa: F811
    from shelf.capture import match_score, site_host

    assert site_host("m.example.com") == site_host("www.example.com") == "example.com"
    assert site_host("mobile.example.com") == "example.com" and site_host("m.co") == "m.co"
    assert site_host("chapters.example.com") == "chapters.example.com"
    assert match_score("https://m.example.com/night-train/chapter-2",
                       ["https://www.example.com/night-train/chapter-1"]) == 2

    nid = client.post("/api/novels", json={"title": "Night Train"}).json()["novel"]["id"]
    desktop = "https://www.example.com/night-train/chapter-2"
    client.post(f"/api/novels/{nid}/chapters", json={"url": desktop, "html": page(2)})
    phone = "https://m.example.com/night-train/chapter-2"
    # The novel is known from the phone site, and the page is in Shelf.
    r = client.get("/api/novels", params={"url": "https://m.example.com/night-train/chapter-3",
                                          "title": "Chapter 3"}).json()
    assert r["identified"] == nid
    assert len(client.get("/api/captures", params={"url": phone}).json()["chapters"]) == 1
    # Sent from the phone, it replaces the capture rather than adding a chapter.
    r = client.post(f"/api/novels/{nid}/chapters",
                    json={"url": phone, "html": page(2, extra="<p>An edit.</p>")}).json()
    assert r["action"] == "updated" and not r.get("other_page")
    (novel,) = client.get("/api/novels").json()["novels"]
    assert novel["id"] == nid and novel["chapters"] == 1


def test_signed_addons_when_the_build_has_them(client, tmp_path, monkeypatch):  # noqa: F811
    from shelf import extensions

    monkeypatch.setattr(extensions, "ADDONS", tmp_path)
    # A build without them (from a checkout): the zips only.
    page = client.get("/").text
    assert 'href="/extension-android.zip"' in page and "/extension.xpi" not in page
    assert client.get("/extension.xpi").status_code == 404

    # A release's: the add-ons signed for this version. Another version's isn't offered.
    version = extensions.manifest("desktop")["version"]
    (tmp_path / f"shelf-capture-{version}.xpi").write_bytes(b"signed desktop")
    (tmp_path / "shelf-capture-android-0.0.1.xpi").write_bytes(b"signed, older")
    page = client.get("/").text
    assert 'href="/extension.xpi"' in page and 'href="/extension-android.zip"' in page
    r = client.get("/extension.xpi")
    assert r.content == b"signed desktop"
    assert r.headers["content-type"] == "application/x-xpinstall"
    assert f'filename="shelf-capture-{version}.xpi"' in r.headers["content-disposition"]
    assert client.get("/extension-android.xpi").status_code == 404

    android = extensions.manifest("android")["version"]
    (tmp_path / f"shelf-capture-android-{android}.xpi").write_bytes(b"signed android")
    page = client.get("/").text
    assert 'href="/extension-android.xpi"' in page and "/extension-android.zip" not in page
    assert client.get("/extension-android.xpi").content == b"signed android"


def test_android_folder_is_a_whole_extension():
    """`web-ext run` in extension-android/ must find every file the pages load (the shared
    ones are links to extension/)."""
    import json
    import re

    root = shelf_dir() / "extension-android"
    if (root / "popup.js").read_bytes().startswith(b"../extension/"):
        pytest.skip("this checkout has no symlinks (Git on Windows)")
    for page in ("popup.html", "options.html"):
        html = (root / page).read_text(encoding="utf-8")
        for src in re.findall(r'(?:src|href)="([^":]+\.(?:js|css))"', html):
            assert (root / src).is_file(), f"{page} loads {src}, missing from extension-android/"
    manifest = json.loads((root / "manifest.json").read_text())
    for icon in [*manifest["icons"].values(), manifest["options_ui"]["page"],
                 manifest["action"]["default_popup"]]:
        assert (root / icon).is_file(), icon
