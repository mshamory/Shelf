"""Machine translation of chapters, with a translation service you choose (off by default).

SHELF_TRANSLATOR picks the service:

- libretranslate: your own LibreTranslate server at SHELF_TRANSLATOR_URL (or a hosted
  one, with SHELF_TRANSLATOR_KEY if it wants a key)
- deepl: DeepL's API, with your SHELF_TRANSLATOR_KEY (a free key ends in ":fx")
- google: Google Cloud Translation (Basic, v2), with an API key
- azure: Microsoft Translator (Azure AI Translator), with a key, and the resource's
  SHELF_TRANSLATOR_REGION unless it's a global resource

Chapters are translated as HTML, a paragraph or so at a time, so their paragraphs,
emphasis and images stay as they were. Each translation is kept in the database by a hash
of the text it came from, so a chapter is sent once, and again only if its text changes
(an edit, a new trim rule, a new capture)."""

from __future__ import annotations

import hashlib
import html as html_lib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass

import httpx
import lxml.html
from lxml import etree
from sqlmodel import Session, select

from . import __version__
from .config import settings
from .db import Translation, utcnow
from .extract import sanitize

log = logging.getLogger("shelf.translate")

USER_AGENT = f"Shelf/{__version__} (self-hosted web novel reader)"
TIMEOUT = 90.0
# Block elements (the only ones sanitize() keeps). The text between them is sent in runs.
BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "ul", "ol", "li", "pre",
          "table", "thead", "tbody", "tr", "th", "td", "figure", "figcaption", "hr", "div"}
RUN = "shelf-run"  # a temporary wrapper around each run of text
FORMATTING = {"em", "strong", "i", "b", "u", "s", "del", "small", "span", "code", "sub", "sup"}


class TranslationError(Exception):
    """The service couldn't translate (shown to the reader)."""


@dataclass(frozen=True)
class Service:
    name: str  # as shown: "Translated by DeepL"
    max_chars: int  # per request
    max_items: int  # texts per request
    send: Callable[[list[str], str], list[str]]
    # Translates the text between tags separately, so emphasis in a sentence breaks it up:
    # sent without its inline formatting.
    plain_inline: bool = False


# -- the services --------------------------------------------------------------------------


def _key() -> str:
    return settings.translator_key.get_secret_value() if settings.translator_key else ""


def _post(url: str, **kwargs) -> httpx.Response:
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    try:
        r = httpx.post(url, headers=headers, timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as e:
        raise TranslationError(f"couldn't reach the translation service ({type(e).__name__})") from e
    if r.status_code >= 400:
        raise TranslationError(_problem(r))
    return r


def _problem(r: httpx.Response) -> str:
    """The service's own error message, briefly, if it gave one."""
    detail = ""
    try:
        data = r.json()
        if isinstance(data, dict):
            err = data.get("error") or data.get("message") or data.get("detail") or ""
            detail = err.get("message", "") if isinstance(err, dict) else str(err)
    except ValueError:
        pass
    known = {401: "the API key was refused", 403: "the API key was refused",
             429: "too many requests; try again later",
             456: "the translation quota is used up"}
    text = known.get(r.status_code, f"the service answered {r.status_code}")
    return f"{text} ({detail[:200]})" if detail else text


def _json(r: httpx.Response):
    try:
        return r.json()
    except ValueError as e:
        raise TranslationError("the service's answer wasn't JSON") from e


def _libretranslate(texts: list[str], target: str) -> list[str]:
    if not settings.translator_url:
        raise TranslationError("SHELF_TRANSLATOR_URL isn't set")
    base = settings.translator_url.rstrip("/")
    key = {"api_key": _key()} if _key() else {}
    # Told to detect the language, LibreTranslate guesses once for all the texts sent
    # together, and can guess wrong (Japanese as Chinese): ask for it, from a sample.
    sample = " ".join(lxml.html.fragment_fromstring(t, create_parent="div").text_content()
                      for t in texts)[:1000]
    found = _json(_post(base + "/detect", json={"q": sample, **key}))
    source = found[0].get("language") if isinstance(found, list) and found else None
    body = {"q": texts, "source": source or "auto", "target": target, "format": "html", **key}
    data = _json(_post(base + "/translate", json=body))
    out = data.get("translatedText") if isinstance(data, dict) else None
    if isinstance(out, str) and len(texts) == 1:  # older servers answer one text with one
        out = [out]
    return out


def _deepl(texts: list[str], target: str) -> list[str]:
    key = _key()
    if not key:
        raise TranslationError("SHELF_TRANSLATOR_KEY isn't set")
    url = settings.translator_url or ("https://api-free.deepl.com" if key.endswith(":fx")
                                      else "https://api.deepl.com")
    # DeepL wants a variety for English and Portuguese.
    lang = {"en": "EN-US", "pt": "PT-BR", "zh": "ZH-HANS"}.get(target.lower(), target.upper())
    data = _json(_post(url.rstrip("/") + "/v2/translate",
                       headers={"Authorization": f"DeepL-Auth-Key {key}"},
                       json={"text": texts, "target_lang": lang, "tag_handling": "html"}))
    return [t.get("text") for t in data.get("translations", [])]


def _google(texts: list[str], target: str) -> list[str]:
    if not _key():
        raise TranslationError("SHELF_TRANSLATOR_KEY isn't set")
    url = settings.translator_url or "https://translation.googleapis.com/language/translate/v2"
    data = _json(_post(url, headers={"X-Goog-Api-Key": _key()},
                       json={"q": texts, "target": target, "format": "html"}))
    return [t.get("translatedText") for t in (data.get("data") or {}).get("translations", [])]


def _azure(texts: list[str], target: str) -> list[str]:
    if not _key():
        raise TranslationError("SHELF_TRANSLATOR_KEY isn't set")
    url = settings.translator_url or "https://api.cognitive.microsofttranslator.com"
    headers = {"Ocp-Apim-Subscription-Key": _key()}
    if settings.translator_region:
        headers["Ocp-Apim-Subscription-Region"] = settings.translator_region
    data = _json(_post(url.rstrip("/") + "/translate", headers=headers,
                       params={"api-version": "3.0", "to": target, "textType": "html"},
                       json=[{"Text": t} for t in texts]))
    return [(item.get("translations") or [{}])[0].get("text") for item in data]


SERVICES = {
    "libretranslate": Service("LibreTranslate", 5_000, 50, _libretranslate, plain_inline=True),
    "deepl": Service("DeepL", 30_000, 50, _deepl),
    "google": Service("Google Translate", 25_000, 128, _google),
    "azure": Service("Microsoft Translator", 25_000, 1000, _azure),
}


def service() -> Service | None:
    """The service set up in SHELF_TRANSLATOR, or None (translation off)."""
    return SERVICES.get(settings.translator.strip().lower())


def check_settings() -> None:
    """Warn at startup about settings that can't work."""
    name = settings.translator.strip().lower()
    if not name:
        return
    if name not in SERVICES:
        log.error("SHELF_TRANSLATOR=%s isn't one of %s: translation is off",
                  settings.translator, ", ".join(SERVICES))
    elif name == "libretranslate" and not settings.translator_url:
        log.error("SHELF_TRANSLATOR=libretranslate needs SHELF_TRANSLATOR_URL")
    elif name != "libretranslate" and not _key():
        log.error("SHELF_TRANSLATOR=%s needs SHELF_TRANSLATOR_KEY", name)


# -- chapters as runs of text --------------------------------------------------------------


def _wrap_runs(el) -> None:
    """Wrap each run of text and inline elements between block elements in <shelf-run>."""
    lead, children = el.text, list(el)
    el.text = None
    rebuilt, run = [], None

    def new_run(text=None):
        r = el.makeelement(RUN, {})
        r.text = text
        rebuilt.append(r)
        return r

    if lead and lead.strip():
        run = new_run(lead)
    else:
        el.text = lead
    for child in children:
        tail, child.tail = child.tail, None
        el.remove(child)
        if not isinstance(child.tag, str):  # a comment
            continue
        if child.tag in BLOCKS:
            run = None
            rebuilt.append(child)
            _wrap_runs(child)
            if tail and tail.strip():
                run = new_run(tail)
            else:
                child.tail = tail
        else:
            if run is None:
                run = new_run()
            run.append(child)
            child.tail = tail
    el.extend(rebuilt)


def _inner(el) -> str:
    return (el.text or "") + "".join(etree.tostring(c, encoding="unicode", method="html")
                                     for c in el)


def _batches(texts: list[str], svc: Service) -> list[list[int]]:
    batches, cur, size = [], [], 0
    for i, t in enumerate(texts):
        if cur and (size + len(t) > svc.max_chars or len(cur) >= svc.max_items):
            batches.append(cur)
            cur, size = [], 0
        cur.append(i)
        size += len(t)
    if cur:
        batches.append(cur)
    return batches


def translate_html(html: str, target: str, svc: Service) -> str:
    """The chapter's HTML, its text translated, its structure the same."""
    root = lxml.html.fragment_fromstring(html, create_parent="div")
    _wrap_runs(root)
    runs = [r for r in root.iter(RUN) if r.text_content().strip()]
    if svc.plain_inline:
        for run in runs:
            for el in [e for e in run.iter() if e is not run and e.tag in FORMATTING]:
                el.drop_tag()
    texts = [_inner(r) for r in runs]
    for batch in _batches(texts, svc):
        out = svc.send([texts[i] for i in batch], target)
        if not isinstance(out, list) or len(out) != len(batch) or \
                not all(isinstance(t, str) for t in out):
            raise TranslationError("the service's answer didn't match what was sent")
        for i, translated in zip(batch, out, strict=True):
            run = runs[i]
            for c in list(run):
                run.remove(c)
            parts = lxml.html.fragments_fromstring(translated) if translated.strip() else [""]
            run.text = parts[0] if parts and isinstance(parts[0], str) else ""
            run.extend(p for p in parts if not isinstance(p, str))
    for run in list(root.iter(RUN)):
        run.drop_tag()
    return sanitize(_inner(root))


# -- kept translations ---------------------------------------------------------------------

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def source_hash(title: str, html: str, target: str, name: str) -> str:
    return hashlib.sha256(f"{name}\0{target}\0{title}\0{html}".encode()).hexdigest()


def kept(session: Session, novel_id: int, title: str, html: str) -> Translation | None:
    svc = service()
    if svc is None:
        return None
    digest = source_hash(title, html, settings.translate_to, settings.translator.strip().lower())
    return session.exec(select(Translation).where(
        Translation.novel_id == novel_id, Translation.source_hash == digest)).first()


def kept_titles(session: Session, novel_id: int) -> dict[str, str]:
    """Translated titles of the novel's chapters translated so far, by chapter URL."""
    if service() is None:
        return {}
    return dict(session.exec(select(Translation.chapter_url, Translation.title).where(
        Translation.novel_id == novel_id, Translation.target == settings.translate_to,
        Translation.title != "")).all())


def translate_chapter(session: Session, novel_id: int, chapter_url: str, title: str,
                      html: str) -> Translation:
    """The chapter's title and text (as shown, after trimming) translated: the kept
    translation, or a new one from the service, kept for next time. Raises
    TranslationError."""
    svc = service()
    if svc is None:
        raise TranslationError("no translation service is set up")
    name, target = settings.translator.strip().lower(), settings.translate_to
    digest = source_hash(title, html, target, name)
    with _locks_guard:
        lock = _locks.setdefault(digest, threading.Lock())
    # One request per chapter, even when it's opened and loaded ahead at the same time.
    try:
        with lock:
            return _kept_or_new(session, novel_id, chapter_url, title, html, svc, name, target,
                                digest)
    finally:
        with _locks_guard:
            _locks.pop(digest, None)


def _kept_or_new(session, novel_id, chapter_url, title, html, svc, name, target, digest):
    found = kept(session, novel_id, title, html)
    if found:
        return found
    log.info("Translating %s with %s (%d characters)", chapter_url, svc.name, len(html))
    # The title goes with the text, in the same requests.
    both = translate_html(f"<h6>{html_lib.escape(title)}</h6>{html}", target, svc)
    head = lxml.html.fragment_fromstring(both, create_parent="div")
    first = head[0] if len(head) and head[0].tag == "h6" else None
    new_title = " ".join(first.text_content().split()) if first is not None else title
    content = both.split("</h6>", 1)[1] if first is not None else both
    # The chapter's older translations (from text it no longer has) aren't needed.
    for old in session.exec(select(Translation).where(
            Translation.novel_id == novel_id, Translation.chapter_url == chapter_url,
            Translation.target == target)).all():
        session.delete(old)
    t = Translation(novel_id=novel_id, chapter_url=chapter_url, source_hash=digest,
                    target=target, service=name, title=new_title or title, content_html=content,
                    created_at=utcnow())
    session.add(t)
    session.commit()
    return t
