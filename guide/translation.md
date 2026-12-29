# Machine translation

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
