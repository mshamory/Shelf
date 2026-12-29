# The browser extension

**Shelf Capture** sends the page you're reading to Shelf exactly as your browser displays it,
after the site's scripts have loaded the chapter. Elements the page hides with CSS are left
out, and text drawn by CSS is kept. Use it for chapters an archive didn't capture well, or to
build a novel without any archive.

- [Installing](#installing)
- [On a phone: Firefox for Android](#on-a-phone-firefox-for-android)
- [Saved web pages](#saved-web-pages), for adding pages without the extension
- [Getting NovelUpdates metadata](#getting-novelupdates-metadata)

## What it does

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

### Whether a page is in Shelf

In the settings, **Show on the toolbar button whether pages are in Shelf** marks the extension's
button as pages load. A grey **✓** means the page is in Shelf. A moment later, once the page
has been read and compared with the capture, the mark turns green (**✓**, same text) or amber
(**≠**, the text has changed; hover over it to see by how much). Only the chapter's text is
compared, so changes to the site's menus, comments or ads don't count, and neither do your own
edits in Shelf. This needs access to all sites, which the browser asks for when you save the setting:
each page's address is sent to your Shelf, and the pages it already has are read to compare.
Nothing is sent to anyone else. On sites whose chapter text changes with every visit, the mark
will always be **≠**.

### What happens to sent chapters

Chapters sent this way are kept when the novel's archive is re-imported, and they take the
place of archived chapters with the same URL or number. The chapter they replace isn't lost:
it's kept in the chapter's **history** (linked from the reader's footer and from *Edit list*),
where you can view earlier versions and restore one. A restore keeps the version it replaces,
so it can be undone the same way. History stays with a chapter across re-imports. If the archive is removed, the novel
stays with just the sent chapters. The raw pages are kept in `data/captures/`.

## Installing

The [website](https://mshamory.github.io/Shelf/#download) links the latest release's downloads.
Shelf has them too, at the bottom of every page.

To install the unsigned extension, download *Browser extension* from the bottom of any Shelf
page (`/extension.zip`) and unzip it.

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

## On a phone: Firefox for Android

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

## Saved web pages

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

## Getting NovelUpdates metadata

NovelUpdates is behind bot protection, and Shelf does not try to get around it. Use one of
these instead, in order of reliability:

1. **Archive the series page with the chapters.** If the WACZ contains a
   `novelupdates.com/series/…` page, Shelf picks up its metadata and cover automatically.
2. **Send the page with the browser extension** (see [above](#what-it-does)).
3. **Upload a saved page.** Open the series page in your browser, save it
   (Ctrl+S → "Web page, HTML only"), and upload it on the novel's page, or together with
   the chapters' saved pages.
4. **Fetch by URL.** A plain HTTP request; it works only if NovelUpdates allows it.

You can also edit the title, authors, genres, tags and status by hand.
