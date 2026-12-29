# Web archives (WACZ)

Each [WACZ](https://specs.webrecorder.net/wacz/latest/) file, e.g. captured with
[ArchiveWeb.page](https://archiveweb.page) or Browsertrix, is one novel. Put it in the library
folder or upload it with **Upload**.

## How a WACZ becomes a novel

Each WACZ file is one novel. The title comes from the NovelUpdates metadata if there is any,
otherwise from the archive's `datapackage.json` title, otherwise from the file name. Every
page in `pages/pages.jsonl` is a candidate chapter:

1. The newest successful capture is read from the WARC.
2. The main content is extracted and sanitised.
3. Pages that are errors, too short, or duplicates are dropped.
4. The remaining chapters are sorted by detected chapter number, then by capture time.

Re-importing an archive after you add more captures keeps your reading progress and your
hidden-page choices, matched by chapter URL, and leaves out the chapters you deleted.

## Reading the archive

Shelf reads pages straight from the archive through its CDXJ index. Without an index it
scans the WARCs, and without a page list it takes every captured HTML page.

## Chapter extraction

Main-content extraction removes navigation, share buttons, comments
and so on. Chapters are numbered (`Chapter 12`, `Ch. 7.5`, `第12章`, `/ch-12/` …) and ordered
by that number. A post covering several chapters (`Chapter 96-97`, `Ch. 7 & 8`) counts for
all of them; in novels that number parts as `Chapter 3-1`, `3-2`, a dash means a part.
Error pages, near-empty pages and duplicate captures (including a post captured again
under a new URL after it was renamed) are skipped. When one chapter number was captured
more than once (e.g. from two sites), one copy is shown and the others are hidden and
marked *duplicate*, so you can switch. A copy much shorter than the others (a stub) is
never preferred; otherwise the site with the most chapters wins. Site names, series names
and aggregator "Read … Online" text in chapter titles are removed; when every page is titled
with just the site name, the chapter's own heading is used. Chapters titled with a
repeated word and a number ("Patron 12", "Volume 3"), with a short name, a number and the
chapter's name ("OVRMMO 106: The Last Stratagem"), or with just a number once the series
and site names are removed ("Series — 17 | Site", when the URL ends in 17 too), are
numbered by it when most unnumbered chapters follow the same pattern. Extras numbered that
way ("OVRMMO 94.5: Extra Edition") stay in the story's order instead of the side stories.
Blog post IDs in addresses (`/2016/09/26/1274/`) aren't taken for chapter numbers.

## Chapters loaded by JavaScript

Chapters fetched by XHR/fetch are found in the
captured JSON. This covers SvelteKit `__data.json`, Nuxt `_payload.json`, Next.js
`_next/data`, Patreon post data and plain JSON APIs, with chapter bodies in HTML, plain text,
ProseMirror/TipTap or Editor.js format. Hidden anti-scraping text and invisible zero-width watermarks are removed.

## Chapters opened from another chapter (Next.js App Router)

Clicking "next chapter" on
these sites fetches `…/chapter-2?_rsc=…` (a React Server Components payload) instead of
a page. Shelf rebuilds the page from that payload and extracts it like an archived page,
or, when the site hands the chapter to its reader script as data (title, number, text),
reads that chapter object. Link prefetches carry no chapter text and are ignored.

## Chapters from the rendered page

When a chapter's network response isn't readable (e.g.
the site sends it encrypted and its script fills in the page), Shelf uses the text the
browser displayed, which ArchiveWeb.page and Browsertrix save with each page. Site menus,
comments, filler lines and invisible watermarks are removed, and pages that scrolled on
into the next chapters are split into chapters.

## Missing chapters

Numbering gaps are listed in the contents and the reader, with the
reason when the archive shows one: not captured, locked with only a preview, or captured only
in encrypted form and never displayed while recording (Shelf doesn't decrypt
site-protected content). Pages captured before their
text loaded ("Verifying access…") are skipped. A hidden chapter doesn't count, so hiding a
wrong page or a bad copy leaves its number missing.

## Images in chapters

A chapter shows only images Shelf has a copy of, so none break when a site moves or goes
away:

- Images in the novel's WACZ archive are shown from it; images in an e-book, from the book.
- When the browser extension sends a chapter, Shelf asks it for the chapter's images it has
  no copy of; the extension reads them as the page does (often from the browser's cache)
  and Shelf keeps them with the novel's captures.
- Site decoration is left out: the same picture in three or more chapters (an avatar, the
  covers of other novels), and logos, buttons and banners (Ko-fi, Patreon, Discord, …).
- Other images are left out: their addresses usually stop working.
- **Save missing images** on a novel's page downloads the left-out images that are still
  online, one at a time, as Shelf (it doesn't pretend to be a browser). A site that refuses
  (an error, a challenge page) isn't asked again in that run; send those chapters again
  from the browser extension instead. Addresses on this computer or your local network are
  never fetched.

Chapters keep their images' original addresses, so an image saved later also shows in
chapters captured before.
