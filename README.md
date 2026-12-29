<p align="center"><img src="src/shelf/static/icons/icon.svg" alt="" width="96" height="96"></p>

# Shelf

A self-hosted reader for local archives of web novels. Drop
[WACZ](https://specs.webrecorder.net/wacz/latest/) files — e.g. captured with
[ArchiveWeb.page](https://archiveweb.page) or Browsertrix — into a folder, and Shelf extracts
the chapters, orders them, and serves them in a clean, distraction-free reader with
metadata from [NovelUpdates](https://www.novelupdates.com). EPUB e-books and pages saved from
the browser can be added too.

**Website:** <https://mshamory.github.io/Shelf/> (overview, screenshots and install steps)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/library-dark.webp">
  <img src="docs/screenshots/library.webp" alt="The library: novel covers with reading lists, chapters left and new-chapter badges">
</picture>

## Screenshots

These show a demo library of invented novels.

| | |
| --- | --- |
| <img src="docs/screenshots/novel.webp" alt="A novel's page with its details, reading list and contents"> | <img src="docs/screenshots/reader.webp" alt="The reader, with a glossary term's description shown"> |
| A novel's page: details from NovelUpdates, your list, and the time left to read | The reader, explaining a glossary term |
| <img src="docs/screenshots/reader-sepia.webp" alt="The reader in sepia with its settings open"> | <img src="docs/screenshots/glossary.webp" alt="A novel's glossary of characters, places and terms"> |
| Reading settings, in sepia | The glossary |
| <img src="docs/screenshots/editor.webp" alt="Editing a chapter's text"> | <img src="docs/screenshots/search.webp" alt="Search results across every chapter"> |
| The chapter editor | Search across every chapter |

<p align="center"><img src="docs/screenshots/reader-phone.webp" alt="The reader on a phone, in dark mode" width="300"><br>On a phone, in dark mode</p>


## Features

- **Novels from what you've saved**: [WACZ web archives](guide/web-archives.md) from
  ArchiveWeb.page or Browsertrix, [EPUB e-books](guide/e-books.md) (a folder of them makes one
  novel in volumes), and pages sent with the [browser extension](guide/browser-extension.md)
  or saved with Ctrl+S.
- **Chapters found and put in order**: Shelf pulls out each chapter's text, also when the site
  loads it with JavaScript, numbers it, drops duplicates and site clutter, and lists the
  chapters that are missing and why.
- **Metadata from NovelUpdates**: title, cover, description, authors, genres, tags, rating and
  status. Shelf doesn't get around bot protection, so it [reads a page you
  saved](guide/browser-extension.md#getting-novelupdates-metadata).
- **A calm reader**: themes, fonts and widths, tap-to-turn pages on a phone, reading aloud,
  word definitions, a glossary of names and terms, a chapter editor with history, and
  [offline reading](guide/reading.md#reading-offline). See [Reading](guide/reading.md).
- **A library that keeps track**: reading lists, new-chapter badges, full-text search, EPUB
  export and an OPDS catalog for e-reader apps. See [The library](guide/library.md).
- **Machine translation** of raw chapters, with your own LibreTranslate server, DeepL, Google
  or Microsoft. See [Machine translation](guide/translation.md).
- **Shelf Capture**, a browser extension for Firefox, Chrome, Edge, Brave and Firefox for
  Android, signed for Firefox in each release.

Shelf works with what you've saved: it doesn't get around bot protection or decrypt
protected chapters, and it won't open EPUBs with DRM.

## Install

Downloads for the latest release are on the [website](https://mshamory.github.io/Shelf/#download).

- **Windows**: run `Shelf-Setup-….exe` from the [latest release](https://github.com/mshamory/Shelf/releases/latest).
- **Docker**: `mkdir -p library data && docker compose up -d` with this repository's
  [`compose.yaml`](compose.yaml), then open <http://localhost:8000>.
- **From source**: `uv sync && uv run shelf`.

Then put your `.wacz` and `.epub` files in the library folder, or upload them. Out of the box
anyone who can reach Shelf can use it; see [Signing in](guide/signing-in.md). All the steps
and settings are in [Installing Shelf](guide/installing.md).

## Guide

- [Installing Shelf](guide/installing.md), with all the [settings](guide/installing.md#settings)
- [Signing in](guide/signing-in.md)
- [The browser extension](guide/browser-extension.md)
- [Web archives (WACZ)](guide/web-archives.md)
- [E-books (EPUB)](guide/e-books.md)
- [The library](guide/library.md)
- [Reading](guide/reading.md)
- [Machine translation](guide/translation.md)
- [Development](guide/development.md), including releases

## Development

```sh
uv sync
uv run pytest
uv run ruff check src tests
```

See [Development](guide/development.md) for how releases are made.

### Built on

- [FastAPI](https://fastapi.tiangolo.com) + [Jinja2](https://jinja.palletsprojects.com):
  web app and templates
- [SQLModel](https://sqlmodel.tiangolo.com) / SQLite: storage
- [warcio](https://github.com/webrecorder/warcio): WARC record parsing
- [trafilatura](https://trafilatura.readthedocs.io): main-content extraction
- [nh3](https://github.com/messense/nh3): HTML sanitising
- [selectolax](https://github.com/rushter/selectolax): HTML parsing for NovelUpdates pages
- [httpx](https://www.python-httpx.org): HTTP client
- [Inter](https://rsms.me/inter/) and [Noto Serif](https://fonts.google.com/noto/specimen/Noto+Serif): typefaces, under the SIL Open Font License
- [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/):
  configuration

## License

Shelf is under the [MIT license](LICENSE). The bundled fonts are under the SIL Open Font License.
