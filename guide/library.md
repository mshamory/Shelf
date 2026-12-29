# The library

## Browsing and searching

The library shows your novels as covers, with *Continue reading* links. Filter it by title,
author, genre or tag, or search the text of every chapter. **Upload** adds WACZ archives,
EPUB e-books and [saved web pages](browser-extension.md#saved-web-pages) from the browser.

## Reading lists

Put each novel on Reading, Plan to read, On hold, Finished or Dropped
(*My list* on the novel's page) and filter the library by list. Opening a chapter moves a
novel that isn't on a list, or is on Plan to read, to Reading.

## New chapters

When an import or a chapter sent from the browser adds chapters after your
place, the novel's cover shows "3 new" until you next read it, and the *New chapters* filter
lists those novels. Each card shows how many chapters are left after your place, and
*Recently updated* sorts by when chapters were last added. Hiding, showing or renumbering
chapters yourself doesn't count as new.

## Hiding and deleting chapters

Pages that aren't chapters can be hidden in *Edit list* on a novel's page; a hidden chapter
stays out of the contents, the reader and exported e-books, and doesn't count as missing.

In *Edit list*, **Delete** removes a chapter sent from the browser
(with its saved page), or one from a WACZ archive. Re-imports of the archive leave a
deleted chapter out, and so do the archive chapters a deleted capture had replaced.
*Bring them back* above the list re-imports the archive's deleted chapters; deleted
captures are gone for good. Chapters from an e-book can only be hidden.

## Exporting as an EPUB

**Download EPUB** on a novel's page makes an e-book of the novel as Shelf shows it: the
chapters in the list (hidden ones left out), with their edited titles and the novel's trim
rules applied, a page for each part or volume with its chapters under it in the contents,
and the cover, title, authors, genres and description. Images Shelf has a copy of (from the
archive, the e-book or the browser extension) go inside the book; others are left out, as
in the reader.

## OPDS catalog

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

If Shelf has a password (see [Signing in](signing-in.md)), give it to the app with any user
name. Without one, anyone who can reach Shelf can download your novels from the catalog.
