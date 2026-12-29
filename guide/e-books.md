# E-books (EPUB)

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

## Series in volumes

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

### E-books for a novel you captured from the browser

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
