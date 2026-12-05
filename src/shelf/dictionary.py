"""Definitions of a word, for the reader's "Define" button, from English Wiktionary.

Shelf asks Wiktionary's definition API (the server does, not your browser) and keeps the
answers for a while. Only the selected word is sent. SHELF_DEFINITIONS=false turns this off."""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from urllib.parse import quote

import httpx
import lxml.html

from . import __version__

log = logging.getLogger("shelf.dictionary")

API = "https://en.wiktionary.org/api/rest_v1/page/definition/{}"
PAGE = "https://en.wiktionary.org/wiki/{}"
USER_AGENT = f"Shelf/{__version__} (self-hosted web novel reader; https://github.com/mshamory/Shelf)"
MAX_WORD = 60
MAX_LANGUAGES = 3
MAX_SENSES = 6  # definitions per part of speech
CACHE_SIZE = 500
CACHE_AGE = 7 * 24 * 3600


class Unavailable(Exception):
    """Wiktionary couldn't be reached."""


_cache: OrderedDict[str, tuple[float, dict | None]] = OrderedDict()
_lock = threading.Lock()


def _text(html: str) -> str:
    if not html or not html.strip():
        return ""
    tree = lxml.html.fragment_fromstring(html, create_parent="div")
    for junk in tree.xpath(".//script | .//style"):
        junk.drop_tree()
    return " ".join(tree.text_content().split())


def _fetch(word: str, timeout: float = 8.0) -> dict | None:
    """Wiktionary's answer for exactly this word, None if it has no entry."""
    with _lock:
        hit = _cache.get(word)
        if hit and time.time() - hit[0] < CACHE_AGE:
            _cache.move_to_end(word)
            return hit[1]
    try:
        r = httpx.get(API.format(quote(word, safe="")), timeout=timeout,
                      headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    except httpx.HTTPError as e:
        raise Unavailable(str(e)) from e
    if r.status_code == 404:
        data = None
    elif r.status_code != 200:
        raise Unavailable(f"Wiktionary answered {r.status_code}")
    else:
        try:
            data = r.json()
        except ValueError as e:
            raise Unavailable("Wiktionary's answer wasn't JSON") from e
        if not isinstance(data, dict):
            data = None
    with _lock:
        _cache[word] = (time.time(), data)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return data


def _entries(data: dict, lang: str) -> tuple[list[dict], list[str]]:
    """Parts of speech with their definitions as plain text; and the words this one is a form
    of ("walked": "walk"). Only in the reader's language, or English, when it has an entry
    in one of those; otherwise the first few languages Wiktionary lists."""
    preferred = [code for code in (lang, "en") if code and data.get(code)]
    codes = preferred[:1] or list(data)[:MAX_LANGUAGES]
    out, bases = [], []
    for code in codes:
        for entry in data.get(code) or []:
            if not isinstance(entry, dict):
                continue
            senses = []
            for d in entry.get("definitions") or []:
                html = (d or {}).get("definition") or ""
                text = _text(html)
                if not text:
                    continue
                example = next((t for t in map(_text, d.get("examples") or []) if t), "")
                senses.append({"text": text, "example": example})
                if "form-of-definition" in html:
                    tree = lxml.html.fragment_fromstring(html, create_parent="div")
                    for a in tree.xpath(".//*[contains(concat(' ', @class, ' '), "
                                         "' form-of-definition-link ')]//a[@title]"):
                        if a.get("title") not in bases:
                            bases.append(a.get("title"))
                if len(senses) >= MAX_SENSES:
                    break
            if senses:
                out.append({"language": entry.get("language") or code,
                            "part": entry.get("partOfSpeech") or "", "senses": senses})
    return out, bases


def define(word: str, lang: str = "") -> dict | None:
    """{"word", "url", "entries": [...]} with the definitions of `word` (also its lower-case
    form, and the word it's a form of), or None if Wiktionary has none."""
    word = " ".join(word.split()).strip(" \t\"'“”‘’()[]「」『』,.;:!?。，、！？…")[:MAX_WORD]
    if not word:
        return None
    entries, found = [], None
    tried = [word] + ([word.lower()] if word.lower() != word else [])
    bases: list[str] = []
    for form in tried:
        data = _fetch(form)
        if not data:
            continue
        found = found or form
        more, its_bases = _entries(data, lang)
        entries += [dict(e, word=form) for e in more]
        bases += [b for b in its_bases if b not in bases and b not in tried]
    if bases:  # "walked": what "walk" means too (one step only)
        data = _fetch(bases[0])
        if data:
            shown = {e["language"] for e in entries}
            entries += [dict(e, word=bases[0]) for e in _entries(data, lang)[0]
                        if e["language"] in shown]
    if not found:
        return None
    return {"word": found, "url": PAGE.format(quote(found.replace(" ", "_"), safe="")),
            "entries": entries}
