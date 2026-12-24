# Interface redesign

A modern, minimal look for Shelf's web app, drawn in FigCraft:
[`shelf-redesign.figcraft`](shelf-redesign.figcraft). The covers and text are from the demo
library of invented novels. [`previews/`](previews) has an image of each screen.

| | |
|---|---|
| ![Library](previews/library.webp) | ![Novel](previews/novel.webp) |
| ![Reader](previews/reader.webp) | ![Foundations](previews/foundations.webp) |
| ![Library on a phone](previews/library-phone.webp) | ![Reader on a phone, dark](previews/reader-phone-dark.webp) |

## Pages in the file

- **Foundations**: the colours (light, dark, sepia), the type scale, the icons and the
  components the screens are built from: buttons, icon button, tabs, search field, chip,
  progress bar, novel card and chapter row.
- **Desktop** (1280 wide): the library, a novel's page, and the reader with its reading
  settings open.
- **Phone** (390 wide): the library, and the reader in the dark theme while reading aloud,
  with a glossary term open.

## The direction

- **Quiet surfaces.** Off-white paper (`#FAFAF9`), white cards, hairline borders
  (`#E7E5E4`), and almost no boxes: sections are set apart by space and type.
- **One accent.** Indigo (`#4F46E5`, `#A5B4FC` in the dark theme) only for progress, new
  chapters and the active choice. Primary buttons are ink (`#1C1917`), not coloured.
- **Two typefaces.** Inter for the interface, Noto Serif for chapters (Sans stays a reader
  setting). Titles are tracked tight, and labels are small capitals in the muted colour.
- **Readable greys.** Secondary text is `#736C67`, which keeps 4.5:1 contrast on every
  surface, fields and tabs included (FigCraft's contrast audit passes).
- **Reading first.** The reader's bar holds only the way back, the chapter picker and three
  buttons (listen, edit, Aa), with a 2 px progress line under it. Settings open as a panel
  with the themes as swatches and segmented controls for font, spacing and width.

## What changes on each screen

- **Library:** a *Continue reading* row with the novels in progress, then the library with
  the reading lists as tabs, a filter field, sorting and *Add* (upload). Cards show
  progress as a thin bar and new chapters as a badge on the cover.
- **Novel:** type, language, year and status in one line above the title. Progress through the
  novel comes before the buttons, the details move to one row of small facts, and
  the chapters are a two-column list where the current chapter is marked *Continue*.
- **Reader:** the chapter number and reading time above a serif title, previous and next
  chapters as two cards at the end. On a phone, reading aloud shows as a floating bar, the
  paragraph being read stays bright and the rest dims.
- **Phone navigation:** a tab bar (Library, Search, Offline, Settings) in place of the footer
  links.

## Building it

The templates use Pico CSS. The colours and spacing map onto Pico's variables
(`--pico-background-color`, `--pico-primary`, …) in `shelf.css`. The components that Pico
doesn't have are the tabs, the cards with progress, the chapter rows and the settings
panel. If Pico's defaults keep getting in the way, it may be simpler to drop it for a
small stylesheet of our own. Inter and Noto Serif would be served from `static/` (both are
under the SIL Open Font License), so the app still needs no outside requests and works
offline.
