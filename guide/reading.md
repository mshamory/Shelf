# Reading

## The reader

**Aa** in the reader's bar sets the theme (light, dark or sepia), font, size, line height,
width and alignment. The ←/→ keys move between chapters, and your place in each novel (the
chapter and how far you scrolled) is saved.

## Reading times

The reader and the chapter list show how long each chapter takes to read, and the novel's
page shows the whole novel's time and what's left after your place, at 250 words a minute. Chinese and Japanese text
counts two characters as a word.

## Reading on a phone

Tap the right or left edge of the screen to turn a page; at the end
of a chapter, the next tap opens the next one (or set taps to change chapter, or do nothing,
under **Aa**). Tapping the middle shows or hides the top bar, which also hides as you scroll
down. The next chapter is loaded ahead, so moving on is instant. See
[Installing Shelf as an app](installing.md#installing-shelf-as-an-app).

## Reading aloud

The speaker button in the reader (or the <kbd>L</kbd> key) reads the
chapter aloud with your browser's own voices, from the first paragraph on screen. It
marks the paragraph being read and scrolls along, unless you scroll away to look at
something else. At the end it opens the next chapter and reads on. Choose a voice and
the speed under **Aa**; voices marked *online* send the text to a speech service (Google's in Chrome, Microsoft's
in Edge), the others work offline. While it reads, the screen stays on (over https).
Which voices there are depends on the browser and system: on Linux, Chromium browsers and
Firefox need speech-dispatcher with a voice such as espeak-ng or Piper. A browser that
won't start speaking on a new page by itself makes the speaker button pulse: tap it to
go on.

## Machine translation

Optionally, read raw chapters translated by your own
LibreTranslate server, DeepL, Google or Microsoft. See
[Machine translation](translation.md).

## Looking up words

Select a word in the reader (double-tap it on a phone) and press
**Define** for its meanings from [English Wiktionary](https://en.wiktionary.org), with
examples. For a form like *strode*, it shows what *stride* means too. **Add to glossary**
saves it with the first meaning. Shelf's server asks Wiktionary for the selected word
only, so it needs internet access. Set `SHELF_DEFINITIONS=false` to remove the button.

## Chapter editor

The pencil in the reader's bar (or the E key) opens the chapter for
fixing typos or removing what trim rules can't (select and delete, *Delete paragraph*,
bold/italic, or the HTML itself). Its title, number and section can be changed there too;
left empty, they're the detected ones. The text before each save stays in the chapter's
history, where *Restore* undoes an edit. Re-imports and re-extraction keep edited text; only sending
the chapter again from the browser replaces it. Trim rules still apply on top of edits.

## Glossary

Each novel has a glossary of names, places and terms, each with a description, marked in the
reader wherever they appear; hover, tap or Tab to one to see what it is. A term matches
its name as a whole word and any aliases, one per line, where `/…/` is a regular
expression (`/Spirit Stones?/`). Select a name in the reader and press **Glossary…** to
add it as a term, or as another name for one; **Edit** in a term's pop-up changes it
without leaving the chapter. The reader's **Aa** settings mark every mention, only the first in each chapter,
or none. Exported EPUBs end with the glossary, each term's first mention in a chapter
linked to it.

## Reading offline

On a phone or computer that reaches Shelf over https (or on `localhost`), chapters can be kept
for reading without a connection. See [Installing Shelf as an app](installing.md#installing-shelf-as-an-app).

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
