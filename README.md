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

- **WACZ parsing**: random-access reads through the archive's CDXJ index; falls back to
  scanning the WARCs when there's no index, and to all captured HTML when there's no page list.
- **Chapters loaded by JavaScript**: chapters fetched by XHR/fetch are found in the
  captured JSON. This covers SvelteKit `__data.json`, Nuxt `_payload.json`, Next.js
  `_next/data`, Patreon post data and plain JSON APIs, with chapter bodies in HTML, plain text,
  ProseMirror/TipTap or Editor.js format. Hidden anti-scraping text and invisible zero-width watermarks are removed.
- **Chapters opened from another chapter (Next.js App Router)**: clicking "next chapter" on
  these sites fetches `…/chapter-2?_rsc=…` (a React Server Components payload) instead of
  a page. Shelf rebuilds the page from that payload and extracts it like an archived page,
  or, when the site hands the chapter to its reader script as data (title, number, text),
  reads that chapter object. Link prefetches carry no chapter text and are ignored.
- **Chapters from the rendered page**: when a chapter's network response isn't readable (e.g.
  the site sends it encrypted and its script fills in the page), Shelf uses the text the
  browser displayed, which ArchiveWeb.page and Browsertrix save with each page. Site menus,
  comments, filler lines and invisible watermarks are removed, and pages that scrolled on
  into the next chapters are split into chapters.
- **Missing chapters**: numbering gaps are listed in the contents and the reader, with the
  reason when the archive shows one: not captured, locked with only a preview, or captured only
  in encrypted form and never displayed while recording (Shelf doesn't decrypt
  site-protected content). Pages captured before their
  text loaded ("Verifying access…") are skipped. A hidden chapter doesn't count, so hiding a
  wrong page or a bad copy leaves its number missing.
- **Deleting chapters**: in *Edit list*, **Delete** removes a chapter sent from the browser
  (with its saved page), or one from a WACZ archive. Re-imports of the archive leave a
  deleted chapter out, and so do the archive chapters a deleted capture had replaced.
  *Bring them back* above the list re-imports the archive's deleted chapters; deleted
  captures are gone for good. Chapters from an e-book can only be hidden.
- **Chapter extraction**: main-content extraction removes navigation, share buttons, comments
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
- **NovelUpdates metadata**: title, cover, description, authors, genres, tags, rating, status,
  associated names, and so on.
- **Reader**: themes (light, dark, sepia), font, size, line-height, width and alignment
  settings, ←/→ keys for chapter navigation, and progress saved per novel (chapter and
  scroll position).
- **Reading times**: each chapter's, in the reader and the chapter list, plus the whole
  novel's and what's left after your place, at 250 words a minute. Chinese and Japanese text
  counts two characters as a word.
- **Reading on a phone**: tap the right or left edge of the screen to turn a page; at the end
  of a chapter, the next tap opens the next one (or set taps to change chapter, or do nothing,
  under **Aa**). Tapping the middle shows or hides the top bar, which also hides as you scroll
  down. The next chapter is loaded ahead, so moving on is instant. See
  [Installing Shelf as an app](#installing-shelf-as-an-app).
- **Reading aloud**: the speaker button in the reader (or the <kbd>L</kbd> key) reads the
  chapter aloud with your browser's own voices, from the first paragraph on screen. It
  marks the paragraph being read and scrolls along, unless you scroll away to look at
  something else. At the end it opens the next chapter and reads on. Choose a voice and
  the speed under **Aa**; voices marked *online* send the text to a speech service (Google's in Chrome, Microsoft's
  in Edge), the others work offline. While it reads, the screen stays on (over https).
  Which voices there are depends on the browser and system: on Linux, Chromium browsers and
  Firefox need speech-dispatcher with a voice such as espeak-ng or Piper. A browser that
  won't start speaking on a new page by itself makes the speaker button pulse: tap it to
  go on.
- **Machine translation** (optional): read raw chapters translated by your own
  LibreTranslate server, DeepL, Google or Microsoft. See
  [Machine translation](#machine-translation).
- **Looking up words**: select a word in the reader (double-tap it on a phone) and press
  **Define** for its meanings from [English Wiktionary](https://en.wiktionary.org), with
  examples. For a form like *strode*, it shows what *stride* means too. **Add to glossary**
  saves it with the first meaning. Shelf's server asks Wiktionary for the selected word
  only, so it needs internet access. Set `SHELF_DEFINITIONS=false` to remove the button.
- **Chapter editor**: the pencil in the reader's bar (or the E key) opens the chapter for
  fixing typos or removing what trim rules can't (select and delete, *Delete paragraph*,
  bold/italic, or the HTML itself). Its title, number and section can be changed there too;
  left empty, they're the detected ones. The text before each save stays in the chapter's
  history, where *Restore* undoes an edit. Re-imports and re-extraction keep edited text; only sending
  the chapter again from the browser replaces it. Trim rules still apply on top of edits.
- **Glossary**: each novel's names, places and terms with a description, marked in the
  reader wherever they appear; hover, tap or Tab to one to see what it is. A term matches
  its name as a whole word and any aliases, one per line, where `/…/` is a regular
  expression (`/Spirit Stones?/`). Select a name in the reader and press **Glossary…** to
  add it as a term, or as another name for one; **Edit** in a term's pop-up changes it
  without leaving the chapter. The reader's **Aa** settings mark every mention, only the first in each chapter,
  or none. Exported EPUBs end with the glossary, each term's first mention in a chapter
  linked to it.
- **Library**: covers, filter by title/author/genre/tag, "continue reading" links, full-text
  chapter search, upload of WACZ files, EPUB e-books and saved web pages from the browser,
  and hiding of non-chapter pages.
- **Reading lists**: put each novel on Reading, Plan to read, On hold, Finished or Dropped
  (*My list* on the novel's page) and filter the library by list. Opening a chapter moves a
  novel that isn't on a list, or is on Plan to read, to Reading.
- **New chapters**: when an import or a chapter sent from the browser adds chapters after your
  place, the novel's cover shows "3 new" until you next read it, and the *New chapters* filter
  lists those novels. Each card shows how many chapters are left after your place, and
  *Recently updated* sorts by when chapters were last added. Hiding, showing or renumbering
  chapters yourself doesn't count as new.
- **OPDS catalog**: browse the library from an e-reader app and download novels as EPUBs
  (see [OPDS catalog](#opds-catalog)).

### Browser extension

**Shelf Capture** sends the page you're reading to Shelf exactly as your browser displays it,
after the site's scripts have loaded the chapter. Elements the page hides with CSS are left
out, and text drawn by CSS is kept. Use it for chapters an archive didn't capture well, or to
build a novel without any archive.

- On a **NovelUpdates series page**, it creates a novel with that page's metadata and cover,
  or applies the metadata to a novel you already have.
- On a **chapter page**, pick the novel; the one whose chapters come from the same site and
  path is preselected. You can also start a new novel. Before you send, it shows the detected
  title and number and whether the page adds a chapter or replaces one. Correct the title or
  number if needed. With text selected, you can send just the selection.
- **Alt+Shift+D** sends a chapter page without asking, when Shelf is sure of both the novel
  and the chapter number. It shows the result and closes. The novel counts as sure when
  the page sits in the same folder as chapters already in Shelf, or when the novel's title or
  one of its alternative names is in the page title or URL, and no other novel fits as well.
  On blogs that file posts by date (`/2026/09/07/series-ch-12/`), the post name has to match
  too, since the date says nothing about the series. When the page would replace a chapter
  that was captured from a different page, the shortcut doesn't send; the menu opens with a
  warning, in case it's the wrong novel. Otherwise the menu opens with a note on what was
  unclear. To change either shortcut, use
  `about:addons` → ⚙ → *Manage Extension Shortcuts* in Firefox, or `chrome://extensions/shortcuts`.
- When you open it on a page that's already in Shelf, it says which chapter and novel, and
  whether the page's text has changed since it was captured.

In the settings, **Show on the toolbar button whether pages are in Shelf** marks the extension's
button as pages load. A grey **✓** means the page is in Shelf. A moment later, once the page
has been read and compared with the capture, the mark turns green (**✓**, same text) or amber
(**≠**, the text has changed; hover over it to see by how much). Only the chapter's text is
compared, so changes to the site's menus, comments or ads don't count, and neither do your own
edits in Shelf. This needs access to all sites, which the browser asks for when you save the setting:
each page's address is sent to your Shelf, and the pages it already has are read to compare.
Nothing is sent to anyone else. On sites whose chapter text changes with every visit, the mark
will always be **≠**.

Chapters sent this way are kept when the novel's archive is re-imported, and they take the
place of archived chapters with the same URL or number. The chapter they replace isn't lost:
it's kept in the chapter's **history** (linked from the reader's footer and from *Edit list*),
where you can view earlier versions and restore one. A restore keeps the version it replaces,
so it can be undone the same way. History stays with a chapter across re-imports. If the archive is removed, the novel
stays with just the sent chapters. The raw pages are kept in `data/captures/`.

To install, download the extension from the link at the bottom of any Shelf page
(`/extension.zip`) and unzip it.

- **Chrome, Edge, Brave**: open `chrome://extensions`, turn on *Developer mode*, choose *Load
  unpacked* and select the unzipped folder.
- **Firefox**: open `about:debugging#/runtime/this-firefox` and choose *Load Temporary
  Add-on…* with the `manifest.json` file. This lasts until Firefox restarts. For a permanent
  install, use *Extension for Firefox* at the bottom of any Shelf page (`/extension.xpi`, in
  the container image and Windows app of a release), or the signed `shelf-capture-….xpi` from
  a [release](https://github.com/mshamory/Shelf/releases/latest), and open it in Firefox (or
  drop it on `about:addons`).

Open the extension (or press Alt+Shift+S) and set Shelf's address under *Settings*. The same
settings are on the extension's options page: *Details* → *Extension options* in Chrome
and Brave, or *Preferences* on its page in `about:addons` in Firefox. The default
is `http://localhost:8000`. If Shelf has a password, enter it there too. If your browser refuses a plain-HTTP address on your network,
serve Shelf over HTTPS through a reverse proxy.

#### On a phone: Firefox for Android

**Shelf Capture for Android** saves the chapter you're reading on your phone. It works like
the desktop extension and uses the same scripts. It has no keyboard shortcuts or toolbar
badge, because Android has neither. Open it from Firefox's menu (**⋮** → *Extensions* →
*Shelf Capture for Android*). It shows whether the page is already in Shelf, preselects the
novel, previews the chapter and sends it.

Under *Settings*, **Send right away when Shelf is sure** does what Alt+Shift+D does on a
computer: opening the extension sends the chapter at once when Shelf can tell the novel and
the chapter number, then closes. When it can't tell, the menu opens as usual. With it on,
saving a chapter while reading takes two taps.

Many sites have a phone version on another address, such as `m.example.com` for
`www.example.com`. Shelf counts `www.`, `m.` and `mobile.` addresses as one site, so a
chapter read on the phone finds its novel, and it replaces the copy captured on a computer
instead of being added again.

Firefox for Android installs only signed add-ons from a file. Each release has one:

1. On the phone, download *Extension for Android* from the bottom of any Shelf page
   (`/extension-android.xpi` in a release's container image or Windows app), or
   `shelf-capture-android-….xpi` from a [release](https://github.com/mshamory/Shelf/releases/latest).
2. In Firefox, open *Settings* → *About Firefox* and tap the Firefox logo five times. Then go
   back to *Settings*, choose *Install add-on from file* and pick the `.xpi`.

The unsigned extension is always at `/extension-android.zip` (the footer's *Extension for
Android* in a build without the signed one) and in each release
(`shelf-capture-android-v….zip`). To sign a
copy you changed, upload it at [addons.mozilla.org/developers](https://addons.mozilla.org/developers/)
and choose *On your own*, or run `web-ext sign --channel unlisted`.

To try it without signing, connect the phone with USB debugging on and run
`web-ext run -t firefox-android --adb-device <device> --firefox-apk org.mozilla.firefox` in
the unzipped folder, or in `src/shelf/extension-android/` in a checkout of Shelf. There, the
shared scripts are links to `src/shelf/extension/`. This installs it until Firefox restarts.
Set Shelf's address to one the phone can reach: its address on your network or its HTTPS
address, not `localhost`.

### Saved web pages

Pages saved from the browser (Ctrl+S) can be uploaded as chapters, one file per page, as
"Web page, HTML only", "Web page, complete" (`.html`) or "Web page, single file" (`.mhtml`).
Use **Upload** on the library page, where you choose the novel or start a new one (its title
is guessed from the pages' titles if you leave it empty), or **Add saved pages** on a novel's
page. Several files can be uploaded at once, also mixed with `.wacz` archives.

- Each page is read like one sent by the extension. The page's address, which numbering and
  matching rely on, comes from the file: Chrome's "saved from" note, the MHTML header, or the
  page's canonical link. A page without any is named after its file.
- A saved NovelUpdates series page among the files sets the novel's metadata (and its title).
- Pages replace chapters with the same address or number; the replaced text stays in the
  chapter's history. Images saved into a local `…_files` folder are left out, since that
  folder isn't uploaded.
- "HTML only" saves the page as the site sent it, so chapters that the site's scripts load
  afterwards may be missing; save "complete" or "single file" for those. Text hidden with
  CSS can't be detected in a saved file, so the extension is better for sites that hide
  anti-scraping text that way.

Like chapters sent from the extension, uploaded pages are kept when an archive is re-imported,
and saving them doesn't need `SHELF_ALLOW_UPLOADS` (which covers archives only).

### Getting NovelUpdates metadata

NovelUpdates is behind bot protection, and Shelf does not try to get around it. Use one of
these instead, in order of reliability:

1. **Archive the series page with the chapters.** If the WACZ contains a
   `novelupdates.com/series/…` page, Shelf picks up its metadata and cover automatically.
2. **Send the page with the browser extension** (see above).
3. **Upload a saved page.** Open the series page in your browser, save it
   (Ctrl+S → "Web page, HTML only"), and upload it on the novel's page, or together with
   the chapters' saved pages.
4. **Fetch by URL.** A plain HTTP request; it works only if NovelUpdates allows it.

You can also edit the title, authors, genres, tags and status by hand.

## Installing on Windows

Download `Shelf-Setup-….exe` from the [latest release](https://github.com/mshamory/Shelf/releases/latest)
(from the first release after 0.3.0) and run it. It needs 64-bit Windows 10 or 11, and no
administrator password, Python or Docker. Shelf opens in your browser, and its icon stays next
to the clock.

The installer isn't signed, so Windows shows "Windows protected your PC": choose *More info*,
then *Run anyway*. With Smart App Control on, Windows 11 may block it altogether.

The icon's menu opens Shelf and the library folder, and has:

- **Start when I sign in**: starts Shelf with Windows, without opening the browser.
- **Let my phone connect**: Shelf normally answers only this computer. This lets devices on your
  network in, with a password that Shelf makes up and shows you. The browser extension then
  needs it too.
- **Download version …**: appears when there's a newer release. Shelf asks GitHub once a day; to
  stop that, quit Shelf and set `"check_updates": false` in `desktop.json` (see below).

Running a newer installer updates Shelf and keeps everything. Uninstalling asks whether to keep
your books and reading progress or delete everything; keeping them is the default. They are in:

| Folder | What's in it |
| --- | --- |
| `%USERPROFILE%\Shelf Library` | Your `.wacz` and `.epub` files |
| `%LOCALAPPDATA%\Shelf` | The database (`data`), copies of it from before updates (`backups`), `shelf.log` and `desktop.json` |

Deleting everything removes these two folders with all that's in them, for good. Folders you set
yourself in `.env` (below) are left alone. To uninstall silently, run `unins000.exe /VERYSILENT`,
and add `/DELETEDATA` to delete the two folders too.

For the other settings, such as [machine translation](#machine-translation), put the variables
in the table below in a file named `.env` in `%LOCALAPPDATA%\Shelf`, one `NAME=value` per line,
and restart Shelf. The app sets the port and who can connect itself.

`windows/build.ps1` builds the installer.

## Running with Docker

```sh
mkdir -p library data
cp ~/Downloads/*.wacz library/
docker compose up -d
```

This pulls the published image, `ghcr.io/mshamory/shelf` (for `linux/amd64` and
`linux/arm64`). `latest` is the newest release and `edge` follows `master`; set `SHELF_IMAGE`
to pick another tag, such as `SHELF_IMAGE=ghcr.io/mshamory/shelf:0.2`. To build from your
checkout instead, run `docker compose up -d --build`.

Then open <http://localhost:8000>. The library is scanned at startup and whenever you press
**Rescan library**. Uploaded files are saved to `library/uploads/`.

| Variable               | Default    | Description                                       |
| ---------------------- | ---------- | ------------------------------------------------- |
| `SHELF_LIBRARY_DIR`    | `/library` | Folder scanned (recursively) for `.wacz`/`.epub`  |
| `SHELF_DATA_DIR`       | `/data`    | SQLite database and cover images                  |
| `SHELF_SCAN_ON_STARTUP`| `true`     | Scan the library when the server starts           |
| `SHELF_ALLOW_UPLOADS`  | `true`     | Allow uploading WACZ/EPUB files in the web UI     |
| `SHELF_FETCH_COVERS`   | `true`     | Download cover images that aren't in the archive  |
| `SHELF_DEFINITIONS`    | `true`     | The reader's **Define** button (asks Wiktionary)  |
| `SHELF_PORT`           | `8000`     | Port to listen on                                 |
| `SHELF_TRANSLATOR`     |            | `libretranslate`, `deepl`, `google` or `azure` (see [Machine translation](#machine-translation)) |
| `SHELF_TRANSLATOR_URL` |            | Your LibreTranslate server, e.g. `http://libretranslate:5000` |
| `SHELF_TRANSLATOR_KEY` |            | The service's API key                             |
| `SHELF_TRANSLATOR_REGION` |         | Azure: your Translator resource's region          |
| `SHELF_TRANSLATE_TO`   | `en`       | The language to translate into                    |
| `SHELF_PASSWORD`       |            | Require this password (see [Signing in](#signing-in)) |
| `SHELF_AUTH_HEADER`    |            | Header a login proxy puts your name in, e.g. `Remote-User` |
| `SHELF_TRUSTED_PROXIES`| `127.0.0.1,::1` | Addresses or networks of your reverse proxy   |
| `SHELF_ALLOWED_HOSTS`  |            | Names Shelf is opened by, e.g. `localhost,127.0.0.1` (see [Signing in](#signing-in)) |

The container runs as UID 1000. Make sure the mounted folders are writable by that user, or
mount `library` read-only and set `SHELF_ALLOW_UPLOADS=false`.

### Signing in

Out of the box, anyone who can reach Shelf can use it. Run it on a network you trust, or
turn on one of these, or both:

- **A password.** Set `SHELF_PASSWORD`, and Shelf asks for it on a sign-in page. You stay
  signed in on that browser for 400 days, or until you choose **Sign out** at the bottom of
  a page. Changing the password signs every browser out. E-reader apps and the browser
  extension send the password instead: give it to the app (any user name will do), and to
  the extension under *Settings*.
- **A login proxy.** If a reverse proxy such as Authelia, Authentik or oauth2-proxy signs you
  in, set `SHELF_AUTH_HEADER` to the header it puts your name in (often `Remote-User`). Set
  `SHELF_TRUSTED_PROXIES` to the address the proxy connects to Shelf from. The default is
  the same machine; for a proxy in another Docker container, use its address or the
  network's range, such as `172.16.0.0/12`. Shelf ignores the header from any other address,
  since anyone could send it.

  E-reader apps and the extension usually can't get past a login page. To use them, also
  set `SHELF_PASSWORD`, and have the proxy let through requests that carry an
  `Authorization` header (or the paths `/opds`, `/api/`, `/covers/` and
  `/novel/*/export.epub`). Shelf checks the password on those itself.

Shelf also uses `SHELF_TRUSTED_PROXIES` to decide whose `X-Forwarded-For` and
`X-Forwarded-Proto` headers to believe, so behind a proxy that serves https, set it even
without a login proxy. The OPDS catalog's links then start with `https://`.

If you run Shelf without a password on your own computer, any website you visit can send it
forms. To refuse those, set `SHELF_ALLOWED_HOSTS` to the names you open Shelf by, separated
by commas, such as `localhost,127.0.0.1`. Shelf then also refuses any other name, so include
every one you use. Behind a reverse proxy, the proxy must pass on the original `Host` header.
It's off by default.

Wrong passwords are limited to 10 every 15 minutes from one address. Shelf keeps the key
that signs its sign-in cookies in `secret_key` in the data folder; deleting it also signs
every browser out.

### Machine translation

Shelf can show chapters machine-translated, for novels you only have raw. It's off until
you pick a translation service. Either run your own [LibreTranslate](https://libretranslate.com),
which is free and keeps the text on your server, or use your API key for a paid service:

| Service | Settings |
|---|---|
| LibreTranslate | `SHELF_TRANSLATOR=libretranslate`, `SHELF_TRANSLATOR_URL=http://libretranslate:5000` (and `SHELF_TRANSLATOR_KEY` if your server wants one) |
| DeepL | `SHELF_TRANSLATOR=deepl`, `SHELF_TRANSLATOR_KEY=…` (a free key ends in `:fx`) |
| Google Cloud Translation | `SHELF_TRANSLATOR=google`, `SHELF_TRANSLATOR_KEY=…` (an API key allowed to use the Cloud Translation API) |
| Microsoft Translator | `SHELF_TRANSLATOR=azure`, `SHELF_TRANSLATOR_KEY=…`, `SHELF_TRANSLATOR_REGION=…` (unless it's a global resource) |

Then press **Translate** on a novel's page to read all its chapters translated, or
**Translate** under a single chapter. Each chapter is translated the first time you open it
(or when Shelf loads it ahead), as HTML, so paragraphs, emphasis and images stay. Its title
is translated with it. The translation is kept in the database and reused. A chapter is sent
again only if its text changes: an edit, a new trim rule, a new capture. The novel's page
and the reader's chapter menu show the titles of chapters translated so far. **show
untranslated** above a chapter shows its text as it is, and so does **show original**
(which also undoes trimming). An EPUB of a translated novel has the chapters translated
so far translated; making it doesn't send the others.

Trim rules apply to the text before it's translated, and the glossary marks terms in the
translated text, so write its terms as they appear in the translation.
`SHELF_TRANSLATE_TO` sets the language to translate into (`en` by default). Paid services
charge by the character of text sent, so a chapter costs about its length: a raw Chinese
chapter is often 2,000 to 4,000 characters. DeepL's free plan includes 500,000 a month.

LibreTranslate's quality is well below DeepL's or Google's, especially for Chinese,
Japanese and Korean. Shelf sends it each paragraph without its italics and bold, which
otherwise break its sentences apart. To run it next to Shelf, add to `compose.yaml`, with
only the languages you need (its models download on the first start, so it takes a few
minutes to be ready):

```yaml
services:
  # ...shelf, with SHELF_TRANSLATOR: "libretranslate"
  #     and SHELF_TRANSLATOR_URL: "http://libretranslate:5000"
  libretranslate:
    image: libretranslate/libretranslate:latest
    environment:
      LT_LOAD_ONLY: "en,zh,ja,ko"
    volumes:
      - libretranslate-models:/home/libretranslate/.local
    restart: unless-stopped

volumes:
  libretranslate-models:
```

## Releases

GitHub Actions runs ruff and the tests on every push and pull request, and publishes the
`edge` image from `master`. To make a release, set the same version in `pyproject.toml` and
`src/shelf/__init__.py`, commit, then push a tag:

```sh
git tag v0.3.0 && git push origin v0.3.0
```

The tag publishes the image as `0.3.0`, `0.3` and `latest` (and `0` from 1.0 on), and creates
a GitHub release with generated notes, the Windows installer, the wheel, the source archive and the browser
extensions (desktop and Android). A tag with a suffix, like `v0.3.0-rc1`, is marked as a pre-release.

The release also carries both extensions signed for Firefox (`shelf-capture-0.4.1.xpi`,
`shelf-capture-android-0.1.1.xpi`), named by the version in their `manifest.json`. When that
version is new, the release sends the add-on to addons.mozilla.org to be signed as an
unlisted add-on (not listed there), which usually takes a few minutes. A version signed
before is downloaded again instead, so **change an extension's version when you change
it**: addons.mozilla.org signs each version once. Signing needs an addons.mozilla.org API
key in the repository secrets `MOZ_JWT_ISSUER` and `MOZ_JWT_SECRET` (from *Tools* → *Manage
API Keys* on addons.mozilla.org); without them the release has only the unsigned zips.

The add-ons are signed first, so the release's wheel, Windows installer and container image
bundle them, and Shelf's footer offers them (`/extension.xpi`, `/extension-android.xpi`).
The image is built once the release is out. The `edge` image and other builds bundle the
signed add-ons a release has for their extension versions, and offer an extension whose
version hasn't been released yet unsigned.

Only a release shows its plain number (in the footer, `/healthz` and the browser
extension). Anything else shows the commit it was built from, like `0.2.0+g359f7ea`, with
`.dirty` if it had uncommitted changes. That includes the `edge` image, other builds, and
Shelf run from a checkout. A Docker image you build yourself needs to be told the commit,
or it shows `0.2.0+local`:

```sh
docker build --build-arg SHELF_BUILD_COMMIT=$(git rev-parse HEAD) -t shelf .
```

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

## Exporting as an EPUB

**Download EPUB** on a novel's page makes an e-book of the novel as Shelf shows it: the
chapters in the list (hidden ones left out), with their edited titles and the novel's trim
rules applied, a page for each part or volume with its chapters under it in the contents,
and the cover, title, authors, genres and description. Images Shelf has a copy of (from the
archive, the e-book or the browser extension) go inside the book; others are left out, as
in the reader.

### Installing Shelf as an app

Shelf can be installed as an app from the browser on a phone or computer: in Chrome or
Edge, *Install app* or *Add to Home screen* in the menu; in Safari on an iPhone or iPad,
*Share* → *Add to Home Screen*. It then opens full screen, without the browser's address bar.

Browsers allow this only over https, or on `localhost`, so on your network serve Shelf through
a reverse proxy with a certificate. The same goes for keeping chapters for offline reading:

- **Save offline** on a novel's page keeps the novel on this device: every chapter, or the
  next 10, 25, 50 or 100 from your place, with their images. Opening one of its chapters
  with a connection tops it up (at most every 10 minutes): new chapters are saved, and the
  next chapters move on with you, letting go of those behind. **Update** downloads them all
  again, to pick up edits and new trim rules.
- **Offline reading**, linked at the bottom of every page, lists what this device keeps and
  how much space it takes. You can save, update or remove novels there, and choose how many
  of the chapters you open are kept as well (30 unless you change it, or none). Each
  browser or installed app keeps its own.
- When Shelf can't be reached, saved chapters and the novel's page still open, and
  **Continue** goes to your place as it was when the novel was saved. Other pages say Shelf
  can't be reached and list what's saved. Your place in chapters read offline isn't saved.
- In browsers that don't load the next chapter ahead by themselves (Firefox, Safari, Brave),
  Shelf's service worker fetches it instead. A copy fetched ahead is used only within 30
  minutes, and not after you send a form (a trim rule or a hidden chapter could change it).
- Signing out of Shelf forgets the kept and saved chapters.

### OPDS catalog

E-reader apps that read OPDS catalogs (KOReader, Thorium Reader, Moon+ Reader, Librera,
Panels and others) can browse Shelf and download novels. Add
`http://<your-shelf-address>/opds` as a catalog in the app. It lists:

- **All novels**, by title
- **Recently updated**: novels with chapters added lately first
- **New chapters**: novels with chapters added since you last read them
- each of your reading lists that has novels on it

You can also search by title, other name, author, genre or tag. Each novel downloads as
the same EPUB that **Download EPUB** makes, so it has the chapters as they are now.
Novels with no chapters are left out.

If Shelf has a password (see [Signing in](#signing-in)), give it to the app with any user
name. Without one, anyone who can reach Shelf can download your novels from the catalog.

## How an EPUB becomes a novel

Each `.epub` file in the library folder (or uploaded with **Upload**) is one novel, like a
WACZ archive. Its title, authors, description, subjects, language, publisher, date and cover
become the novel's metadata, until you add NovelUpdates metadata or edit it.

- Chapters follow the book's table of contents, in the book's reading order. An entry can
  start a chapter at an anchor inside a file; files the contents don't list continue the
  chapter before them, unless they start with a heading of their own (books that list a
  whole volume as one entry). A book without usable contents is split at its chapter
  headings or at label lines such as "[Chapter 31]".
- Covers, title pages, copyright pages, the contents page and other short pages are left out.
- When chapter numbers start again (Book 2, Chapter 1), the contents' groups become sections.
- Images stay in the book and are shown from it.
- Books with DRM are refused: Shelf doesn't decrypt protected content.

### Series in volumes

EPUBs together in a folder of the library are volumes of one novel, each volume its own
section ("Volume 3", or "Volume 10: The Martyr Walks Alone" when volumes have their own
subtitles). Only EPUBs directly in the library folder, or in `uploads/`, are novels of their own.

```
library/
  Ishura/
    Ishura - Volume 01.epub
    Ishura - Volume 02.epub
  A Standalone Book.epub
```

- Volumes are ordered by the volume number in their title or file name ("Vol. 2",
  "Volume 08", "Vol. II", a trailing "9"), else by file name.
- The novel is named for the series the volume titles share, else for the folder. Its
  description and cover come from the first volume.
- Adding, removing or replacing a volume re-imports the novel on the next scan; reading
  progress, hidden chapters and your edits stay.
- A volume that can't be read (DRM, a broken file) is left out and named on the novel's
  page; the other volumes are imported.
- To upload, tick **The e-books are volumes of one novel** in **Upload** (they're saved in a
  folder under `uploads/`), or use **Add volumes** on a novel that is a folder of volumes.

#### E-books for a novel you captured from the browser

When you've been reading a novel chapter by chapter with the browser extension and get its
e-books, use **Add volumes** on that novel (or choose it under **Add saved pages and e-book
volumes to** in **Upload**). The e-books become its folder of volumes, and each book chapter
replaces the captured chapter with the same URL or number. The captured text stays in that
chapter's **History**, where you can restore it. Your reading place, metadata, trim rules and
glossary stay. Captured chapters the books don't have stay too.

A folder of volumes copied into the library becomes a novel of its own on the next scan. To
join it to the captured novel, open the new novel and use **Combine with a captured novel**.
This works the same as **Add volumes** and removes the separate novel. Combining a WACZ
archive keeps the captured chapters instead, as a re-import does.

## Development

```sh
uv sync
uv run shelf            # http://localhost:8000, uses ./library and ./data
uv run pytest
uv run ruff check src tests
```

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
