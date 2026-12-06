"""Machine translation: the services' APIs (faked here), chapters kept translated, the reader."""

import httpx
import pytest
from pydantic import SecretStr

from shelf import translate

from .conftest import build_wacz
from .test_app import client  # noqa: F401  (fixture)
from .test_reading import novel_state


@pytest.fixture
def service(monkeypatch):
    """A fake of whichever service is set up: answers each text with "[EN]" + the text."""
    from shelf.config import settings

    sent = []
    state = {"status": 200}

    def post(url, headers=None, json=None, params=None, **kwargs):
        sent.append({"url": url, "headers": headers, "json": json, "params": params})
        if url.endswith("/detect"):
            return httpx.Response(200, json=[{"language": "zh", "confidence": 90}])
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"message": "Quota exceeded"})
        if "deepl" in url:
            return httpx.Response(200, json={"translations": [
                {"text": "[EN]" + t, "detected_source_language": "ZH"} for t in json["text"]]})
        if "googleapis" in url:
            return httpx.Response(200, json={"data": {"translations": [
                {"translatedText": "[EN]" + t} for t in json["q"]]}})
        if "microsofttranslator" in url:
            return httpx.Response(200, json=[{"translations": [{"text": "[EN]" + t["Text"]}]}
                                             for t in json])
        return httpx.Response(200, json={"translatedText": ["[EN]" + t for t in json["q"]]})

    monkeypatch.setattr(translate.httpx, "post", post)
    monkeypatch.setattr(settings, "translator", "deepl")
    monkeypatch.setattr(settings, "translator_key", SecretStr("secret:fx"))
    monkeypatch.setattr(settings, "translator_url", "")
    return sent, state


@pytest.mark.parametrize("name, url, check", [
    ("deepl", "https://api-free.deepl.com/v2/translate",
     lambda r: r["headers"]["Authorization"] == "DeepL-Auth-Key secret:fx"
     and r["json"]["target_lang"] == "EN-US" and r["json"]["tag_handling"] == "html"),
    ("google", "https://translation.googleapis.com/language/translate/v2",
     lambda r: r["headers"]["X-Goog-Api-Key"] == "secret:fx" and r["json"]["format"] == "html"),
    ("azure", "https://api.cognitive.microsofttranslator.com/translate",
     lambda r: r["headers"]["Ocp-Apim-Subscription-Key"] == "secret:fx"
     and r["headers"]["Ocp-Apim-Subscription-Region"] == "westeurope"
     and r["params"] == {"api-version": "3.0", "to": "en", "textType": "html"}),
    ("libretranslate", "http://lt:5000/translate",
     lambda r: r["json"]["source"] == "zh" and r["json"]["format"] == "html"
     and r["json"]["api_key"] == "secret:fx"),
])
def test_services(service, monkeypatch, name, url, check):
    from shelf.config import settings

    sent, _ = service
    monkeypatch.setattr(settings, "translator", name)
    monkeypatch.setattr(settings, "translator_region", "westeurope")
    if name == "libretranslate":
        monkeypatch.setattr(settings, "translator_url", "http://lt:5000/")
    html = "<p>你好 <em>世界</em></p>Loose<br>text<ul><li>一</li></ul><p><img src=\"/a.png\"></p>"
    out = translate.translate_html(html, "en", translate.service())
    # LibreTranslate gets sentences without their emphasis (see translate.Service).
    em = "世界" if name == "libretranslate" else "<em>世界</em>"
    assert out == (f"<p>[EN]你好 {em}</p>[EN]Loose<br>text<ul><li>[EN]一</li></ul>"
                   '<p><img src="/a.png"></p>')
    if name == "libretranslate":  # first, which language it is
        detect = sent.pop(0)
        assert detect["url"] == "http://lt:5000/detect" and detect["json"]["q"].startswith("你好")
    assert len(sent) == 1 and sent[0]["url"] == url and check(sent[0])


def test_batches_and_bad_answers(service, monkeypatch):
    svc = translate.Service("Fake", 10, 2, lambda texts, target: ["x"] * len(texts))
    assert translate.translate_html("<p>aaaaaaa</p><p>bbbbbbb</p><p>c</p>", "en", svc) == \
        "<p>x</p><p>x</p><p>x</p>"
    assert translate._batches(["aaaaaaa", "bbbbbbb", "c", "d", "e"], svc) == [[0], [1, 2], [3, 4]]
    short = translate.Service("Fake", 100, 10, lambda texts, target: ["x"])
    with pytest.raises(translate.TranslationError, match="didn't match"):
        translate.translate_html("<p>a</p><p>b</p>", "en", short)
    # What comes back is sanitized like any chapter.
    evil = translate.Service("Fake", 100, 10,
                             lambda texts, target: ['<script>x</script><a onclick="y">z</a>'])
    assert translate.translate_html("<p>a</p>", "en", evil) == "<p>z</p>"


def test_reader_translates(client, service):  # noqa: F811
    from shelf.config import settings

    sent, state = service
    build_wacz(settings.library_dir / "night-train.wacz")
    from shelf.library import scan_library

    scan_library()
    _, ids = novel_state(1)

    # Off for the novel: a link translates one chapter.
    page = client.get(f"/chapter/{ids[0]}").text
    assert f'href="/chapter/{ids[0]}?translate=1"' in page and "[EN]" not in page
    page = client.get(f"/chapter/{ids[0]}?translate=1").text
    assert "[EN]" in page and "Machine-translated by DeepL" in page
    assert "<h1 title=" in page and "<title>[EN]" in page  # the title too
    assert len(sent) == 1

    # On for the novel: every chapter, each sent once.
    assert "Translate</button>" in client.get("/novel/1").text
    client.post("/novel/1/translate", data={"on": "true"})
    assert novel_state(1)[0].translate
    page = client.get(f"/chapter/{ids[0]}").text
    assert "[EN]" in page and f'href="/chapter/{ids[0]}?translate=0">show untranslated' in page
    assert len(sent) == 1  # kept from before
    client.get(f"/chapter/{ids[1]}")
    client.get(f"/chapter/{ids[1]}")
    assert len(sent) == 2
    assert "[EN]" not in client.get(f"/chapter/{ids[1]}?translate=0").text
    assert "[EN]" not in client.get(f"/chapter/{ids[1]}?original=1").text

    # A service that fails: the chapter as it is, and why.
    state["status"] = 456
    page = client.get(f"/chapter/{ids[2]}").text
    assert "[EN]" not in page
    assert "Couldn't translate this chapter: the translation quota is used up" in page
    assert "secret" not in page

    # Re-importing recreates the chapters; their translations are still there.
    state["status"] = 200
    client.post("/novel/1/reimport")
    _, ids = novel_state(1)
    assert "[EN]" in client.get(f"/chapter/{ids[1]}").text and len(sent) == 3  # 3: the 456

    # The EPUB has the chapters translated so far, translated; nothing more is sent.
    import io
    import zipfile

    epub = zipfile.ZipFile(io.BytesIO(client.get("/novel/1/export.epub").content))
    chapters = sorted(n for n in epub.namelist() if n.startswith("OEBPS/c0"))
    texts = [epub.read(n).decode() for n in chapters]
    assert "[EN]" in texts[1] and "[EN]" not in texts[3] and len(sent) == 3

    client.post("/novel/1/translate", data={})
    assert not novel_state(1)[0].translate


def test_no_service(client, monkeypatch):  # noqa: F811
    from shelf.config import settings

    monkeypatch.setattr(settings, "translator", "")
    build_wacz(settings.library_dir / "night-train.wacz")
    from shelf.library import scan_library

    scan_library()
    _, ids = novel_state(1)
    assert "?translate=1" not in client.get(f"/chapter/{ids[0]}").text
    assert "Translate</button>" not in client.get("/novel/1").text
    client.post("/novel/1/translate", data={"on": "true"})
    assert not novel_state(1)[0].translate
