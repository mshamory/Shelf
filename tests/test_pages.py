"""Long chapter lists come in pages, on the novel page and in the reader's jump-to list."""

import re

from sqlmodel import Session

from .test_app import client  # noqa: F401  (fixture)

NUMBERS = [n for n in range(1, 452) if n != 300]  # 450 chapters; 300 is missing


def long_novel(client):  # noqa: F811
    from shelf.db import Chapter, get_engine

    nid = client.post("/api/novels", json={"title": "Long Road"}).json()["novel"]["id"]
    with Session(get_engine()) as s:
        chapters = [Chapter(novel_id=nid, position=i, number=n, title=f"Chapter {n}",
                            url=f"https://example.com/long/{n}/", origin="browser",
                            content_html=f"<p>The road, part {n}.</p>")
                    for i, n in enumerate(NUMBERS)]
        s.add_all(chapters)
        s.commit()
        return nid, {c.number: c.id for c in chapters}


def selected_page(page: str) -> str:
    nav = page[page.index('class="chapter-pages"'):]
    return re.search(r'<option value="\d+" selected>([^<]+)</option>', nav).group(1)


def test_the_chapter_list_comes_in_pages(client):  # noqa: F811
    nid, ids = long_novel(client)
    # No place yet: the first page.
    page = client.get(f"/novel/{nid}").text
    assert selected_page(page) == "1–200" and "Chapters <small>450" in page
    assert f'id="ch-{ids[1]}"' in page and f'id="ch-{ids[201]}"' not in page
    assert 'rel="next"' in page and 'rel="prev"' not in page
    assert ">201–401</option>" in page and ">402–451</option>" in page

    # It opens on the page with your place, which has the missing chapter.
    client.post("/api/progress", json={"chapter_id": ids[250], "position": 0.5})
    page = client.get(f"/novel/{nid}").text
    assert selected_page(page) == "201–401"
    assert f'id="ch-{ids[250]}" class="current' in page
    assert "Missing: chapter 300 <small>" in page
    assert "Missing: chapter 300 <small>" not in client.get(f"/novel/{nid}?page=1").text
    last = client.get(f"/novel/{nid}?page=3").text
    assert f'id="ch-{ids[451]}"' in last and 'rel="next"' not in last

    # Editing a chapter comes back to its page of the editing list.
    edit = client.get(f"/novel/{nid}?hidden=1&at={ids[420]}").text
    assert selected_page(edit) == "402–451" and 'name="hidden" value="1"' in edit
    assert f"/novel/{nid}?hidden=1&amp;page=2" in edit
    r = client.post(f"/chapter/{ids[420]}/toggle-hidden")
    assert r.url.query == f"hidden=1&at={ids[420]}".encode()
    assert f'id="ch-{ids[420]}" class=" is-hidden"' in r.text


def test_the_readers_chapter_list_is_this_chapters_page(client):  # noqa: F811
    nid, ids = long_novel(client)
    page = client.get(f"/chapter/{ids[250]}").text
    toc = page[page.index('<select id="toc"'):page.index("</select>")]
    assert f'<option value="{ids[1]}">Chapters 1–200</option>' in toc
    assert f'<option value="{ids[402]}">Chapters 402–451</option>' in toc
    assert f'<option value="{ids[250]}" selected>Chapter 250</option>' in toc
    assert f'value="{ids[201]}"' in toc and f'value="{ids[199]}"' not in toc
    assert "Chapter 250 of 450" in page
    # Previous and next cross the pages.
    page = client.get(f"/chapter/{ids[201]}").text
    assert "<small>Previous</small><strong>Chapter 200</strong>" in page
    assert f'href="/novel/{nid}?at={ids[201]}" class="chapter-contents"' in page
