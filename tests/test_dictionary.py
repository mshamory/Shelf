"""Looking up a selected word: Wiktionary's answers made readable (no network here)."""

import httpx
import pytest

from shelf import dictionary

from .test_app import client  # noqa: F401  (fixture)

FORM = ('<span class="form-of-definition use-with-mention">simple past of '
        '<span class="form-of-definition-link"><i><a href="/wiki/stride#English" '
        'title="stride">stride</a></i></span></span>')
PAGES = {
    "strode": {"en": [{"partOfSpeech": "Verb", "language": "English",
                       "definitions": [{"definition": FORM}]}]},
    "stride": {
        "en": [{"partOfSpeech": "Verb", "language": "English", "definitions": [
            {"definition": "To walk with <b>long</b> steps.",
             "examples": ["He <i>strode</i> across the hall."]},
            {"definition": " "}]}],
        "sco": [{"partOfSpeech": "Verb", "language": "Scots",
                 "definitions": [{"definition": "Scots sense"}]}],
    },
    "Lantern": {"de": [{"partOfSpeech": "Noun", "language": "German",
                        "definitions": [{"definition": "plural of Lanterne"}]}]},
    "lantern": {"en": [{"partOfSpeech": "Noun", "language": "English",
                        "definitions": [{"definition": "A case for a light.<script>x</script>"}]}]},
    "剣": {"ja": [{"partOfSpeech": "Noun", "language": "Japanese",
                  "definitions": [{"definition": "sword"}]}],
          "zh": [{"partOfSpeech": "Noun", "language": "Chinese",
                  "definitions": [{"definition": "sword (Chinese)"}]}]},
}


@pytest.fixture
def wiktionary(monkeypatch):
    asked = []

    def get(url, **kwargs):
        word = httpx.URL(url).path.rsplit("/", 1)[1]
        asked.append(word)
        if word == "offline":
            raise httpx.ConnectError("no network")
        page = PAGES.get(word)
        return httpx.Response(200 if page else 404, json=page or {"detail": "none"})

    monkeypatch.setattr(dictionary.httpx, "get", get)
    monkeypatch.setattr(dictionary, "_cache", type(dictionary._cache)())
    return asked


def test_definitions_follow_word_forms(wiktionary):
    found = dictionary.define("“strode,”")
    assert found["word"] == "strode"
    assert found["url"] == "https://en.wiktionary.org/wiki/strode"
    assert [(e["word"], e["language"]) for e in found["entries"]] == [
        ("strode", "English"), ("stride", "English")]  # not the Scots one
    assert found["entries"][0]["senses"] == [{"text": "simple past of stride", "example": ""}]
    assert found["entries"][1]["senses"] == [
        {"text": "To walk with long steps.", "example": "He strode across the hall."}]
    # Asked once, then remembered.
    dictionary.define("strode")
    assert wiktionary == ["strode", "stride"]


def test_definitions_lower_case_and_language(wiktionary):
    found = dictionary.define("Lantern")
    assert [(e["word"], e["language"]) for e in found["entries"]] == [
        ("Lantern", "German"), ("lantern", "English")]
    assert found["entries"][1]["senses"][0]["text"] == "A case for a light."
    assert [e["language"] for e in dictionary.define("剣", "zh")["entries"]] == ["Chinese"]
    assert [e["language"] for e in dictionary.define("剣")["entries"]] == ["Japanese", "Chinese"]
    assert dictionary.define("nothing") is None
    assert dictionary.define(" … ") is None


def test_define_route(client, wiktionary, monkeypatch):  # noqa: F811
    from shelf.config import settings

    r = client.get("/api/define", params={"word": "strode"})
    assert r.status_code == 200 and r.json()["entries"][1]["word"] == "stride"
    assert client.get("/api/define", params={"word": "nothing"}).status_code == 404
    r = client.get("/api/define", params={"word": "offline"})
    assert r.status_code == 502 and "Wiktionary" in r.json()["detail"]
    assert client.get("/api/define", params={"word": " "}).status_code == 400

    monkeypatch.setattr(settings, "definitions", False)
    assert client.get("/api/define", params={"word": "strode"}).status_code == 404
